import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ralph_ado.database import Base


def _new_uuid() -> str:
    return str(uuid.uuid4())


class ChangeSetORM(Base):
    __tablename__ = "change_sets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    entry_point: Mapped[str] = mapped_column(String(10), nullable=False)
    requested_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    change_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    affected_artifacts: Mapped[list | None] = mapped_column(JSON, nullable=True)
    iac_pr_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    target_environment: Mapped[str] = mapped_column(
        String(20), nullable=False, default="sandbox"
    )
    apply_status: Mapped[str] = mapped_column(String(20), nullable=False, default="idle")
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),  # noqa: UP017
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),  # noqa: UP017
        onupdate=lambda: datetime.now(timezone.utc),  # noqa: UP017
    )
