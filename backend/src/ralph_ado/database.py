# ruff: noqa: I001
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from collections.abc import AsyncGenerator

from ralph_ado.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        # Create missing tables, and if the change_sets table exists but is missing
        # the iac_pr_url column, add it via ALTER TABLE. This keeps local SQLite
        # databases in sync without requiring manual drops during development.
        def _sync_create_or_alter(sync_conn):
            from sqlalchemy import inspect as sa_inspect
            from sqlalchemy import text

            inspector = sa_inspect(sync_conn)
            tables = inspector.get_table_names()
            if "change_sets" not in tables:
                # Fresh DB: create all tables
                Base.metadata.create_all(bind=sync_conn)
                return

            # Table exists: check for the iac_pr_url column and add it if missing
            cols = [col["name"] for col in inspector.get_columns("change_sets")]
            if "iac_pr_url" not in cols:
                # SQLite supports adding a column with ALTER TABLE ... ADD COLUMN
                sync_conn.execute(text("ALTER TABLE change_sets ADD COLUMN iac_pr_url TEXT"))
            if "affected_artifacts" not in cols:
                sync_conn.execute(
                    text("ALTER TABLE change_sets ADD COLUMN affected_artifacts JSON")
                )
            if "apply_status" not in cols:
                sync_conn.execute(
                    text(
                        "ALTER TABLE change_sets ADD COLUMN apply_status VARCHAR(20)"
                        " NOT NULL DEFAULT 'idle'"
                    )
                )

            # Create subscriptions and notifications tables if they do not exist yet
            if "subscriptions" not in tables:
                Base.metadata.tables["subscriptions"].create(bind=sync_conn)
            if "notifications" not in tables:
                Base.metadata.tables["notifications"].create(bind=sync_conn)

        await conn.run_sync(_sync_create_or_alter)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
