"""Verification tests for SubscriptionORM and NotificationORM (closes blocked task 61).

Confirms that:
- Both models are importable from ralph_ado.models.
- Both tables are created by Base.metadata.create_all.
- Basic ORM round-trips work correctly.
- The unique constraint on (subscriber, artifact_prefix) is enforced.
- The foreign-key relationship from notifications.change_set_id to change_sets.id
  is declared (SQLite does not enforce FKs by default without PRAGMA, so we verify
  the column is wired correctly at the ORM level by checking a valid insert succeeds
  and an orphan insert with an arbitrary unknown id is stored; FK enforcement is an
  integration concern tested against a real DB engine with FKs on).
"""

import pytest
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401 - ensures all ORM models are registered with Base
from ralph_ado.database import Base
from ralph_ado.models.change_set import ChangeSetORM
from ralph_ado.models.notification import NotificationORM
from ralph_ado.models.subscription import SubscriptionORM

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
async def async_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def async_session(async_engine):
    factory = async_sessionmaker(async_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest.fixture
async def engine_with_fk():
    """Engine with SQLite FK enforcement enabled via PRAGMA foreign_keys = ON."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text("PRAGMA foreign_keys = ON"))
    return engine


# ---------------------------------------------------------------------------
# Import and table structure
# ---------------------------------------------------------------------------


def test_subscription_orm_importable():
    """SubscriptionORM must be importable from ralph_ado.models."""
    from ralph_ado.models import SubscriptionORM as S  # noqa: F401
    assert S.__tablename__ == "subscriptions"


def test_notification_orm_importable():
    """NotificationORM must be importable from ralph_ado.models."""
    from ralph_ado.models import NotificationORM as N  # noqa: F401
    assert N.__tablename__ == "notifications"


async def test_tables_created(async_engine):
    """Both tables must exist after Base.metadata.create_all."""
    async with async_engine.connect() as conn:
        table_names = await conn.run_sync(
            lambda sync_conn: sa_inspect(sync_conn).get_table_names()
        )
    assert "subscriptions" in table_names
    assert "notifications" in table_names


async def test_subscription_columns(async_engine):
    """subscriptions table must have all expected columns."""
    async with async_engine.connect() as conn:
        cols = await conn.run_sync(
            lambda sync_conn: [
                c["name"] for c in sa_inspect(sync_conn).get_columns("subscriptions")
            ]
        )
    assert "id" in cols
    assert "subscriber" in cols
    assert "artifact_prefix" in cols
    assert "created_at" in cols


async def test_notification_columns(async_engine):
    """notifications table must have all expected columns."""
    async with async_engine.connect() as conn:
        cols = await conn.run_sync(
            lambda sync_conn: [
                c["name"] for c in sa_inspect(sync_conn).get_columns("notifications")
            ]
        )
    assert "id" in cols
    assert "subscriber" in cols
    assert "change_set_id" in cols
    assert "change_set_title" in cols
    assert "event_type" in cols
    assert "old_status" in cols
    assert "new_status" in cols
    assert "created_at" in cols


# ---------------------------------------------------------------------------
# SubscriptionORM round-trip
# ---------------------------------------------------------------------------


async def test_subscription_orm_roundtrip(async_session: AsyncSession):
    """Insert a subscription, flush, and read it back."""
    row = SubscriptionORM(subscriber="alice@example.com", artifact_prefix="Custom.")
    async_session.add(row)
    await async_session.flush()

    fetched = await async_session.get(SubscriptionORM, row.id)
    assert fetched is not None
    assert fetched.subscriber == "alice@example.com"
    assert fetched.artifact_prefix == "Custom."
    assert fetched.created_at is not None


async def test_subscription_unique_constraint(async_session: AsyncSession):
    """Inserting a duplicate (subscriber, artifact_prefix) pair must raise IntegrityError."""
    row1 = SubscriptionORM(subscriber="alice@example.com", artifact_prefix="Custom.")
    row2 = SubscriptionORM(subscriber="alice@example.com", artifact_prefix="Custom.")
    async_session.add(row1)
    await async_session.flush()

    async_session.add(row2)
    with pytest.raises(IntegrityError):
        await async_session.flush()


async def test_subscription_different_subscribers_allowed(async_session: AsyncSession):
    """Two different subscribers may share the same artifact_prefix."""
    row1 = SubscriptionORM(subscriber="alice@example.com", artifact_prefix="Custom.")
    row2 = SubscriptionORM(subscriber="bob@example.com", artifact_prefix="Custom.")
    async_session.add(row1)
    async_session.add(row2)
    await async_session.flush()  # must not raise

    assert row1.id != row2.id


async def test_subscription_same_subscriber_different_prefix(async_session: AsyncSession):
    """One subscriber may have multiple distinct prefix subscriptions."""
    row1 = SubscriptionORM(subscriber="alice@example.com", artifact_prefix="Custom.")
    row2 = SubscriptionORM(subscriber="alice@example.com", artifact_prefix="Scrum.")
    async_session.add(row1)
    async_session.add(row2)
    await async_session.flush()  # must not raise

    assert row1.id != row2.id


# ---------------------------------------------------------------------------
# NotificationORM round-trip
# ---------------------------------------------------------------------------


async def _create_change_set(session: AsyncSession) -> ChangeSetORM:
    cs = ChangeSetORM(
        title="Test change set",
        entry_point="prompt",
        requested_by="tester",
        change_payload={},
    )
    session.add(cs)
    await session.flush()
    return cs


async def test_notification_orm_roundtrip(async_session: AsyncSession):
    """Insert a notification linked to an existing change set and read it back."""
    cs = await _create_change_set(async_session)

    notif = NotificationORM(
        subscriber="alice@example.com",
        change_set_id=cs.id,
        change_set_title=cs.title,
        event_type="status_changed",
        old_status="draft",
        new_status="proposed",
    )
    async_session.add(notif)
    await async_session.flush()

    fetched = await async_session.get(NotificationORM, notif.id)
    assert fetched is not None
    assert fetched.subscriber == "alice@example.com"
    assert fetched.change_set_id == cs.id
    assert fetched.change_set_title == "Test change set"
    assert fetched.event_type == "status_changed"
    assert fetched.old_status == "draft"
    assert fetched.new_status == "proposed"
    assert fetched.created_at is not None


async def test_notification_default_event_type(async_session: AsyncSession):
    """event_type must default to 'status_changed' when not supplied."""
    cs = await _create_change_set(async_session)

    notif = NotificationORM(
        subscriber="bob@example.com",
        change_set_id=cs.id,
        change_set_title=cs.title,
    )
    async_session.add(notif)
    await async_session.flush()

    assert notif.event_type == "status_changed"


async def test_notification_nullable_statuses(async_session: AsyncSession):
    """old_status and new_status are nullable and may be omitted."""
    cs = await _create_change_set(async_session)

    notif = NotificationORM(
        subscriber="carol@example.com",
        change_set_id=cs.id,
        change_set_title=cs.title,
        event_type="created",
    )
    async_session.add(notif)
    await async_session.flush()

    fetched = await async_session.get(NotificationORM, notif.id)
    assert fetched is not None
    assert fetched.old_status is None
    assert fetched.new_status is None


async def test_notification_fk_enforced(engine_with_fk):
    """Inserting a notification with a non-existent change_set_id must raise IntegrityError."""
    factory = async_sessionmaker(engine_with_fk, expire_on_commit=False)
    async with factory() as session:
        async with engine_with_fk.connect() as conn:
            await conn.execute(text("PRAGMA foreign_keys = ON"))

        notif = NotificationORM(
            subscriber="dave@example.com",
            change_set_id="00000000-0000-0000-0000-000000000000",  # does not exist
            change_set_title="Ghost",
        )
        session.add(notif)
        with pytest.raises(IntegrityError):
            await session.flush()

    await engine_with_fk.dispose()
