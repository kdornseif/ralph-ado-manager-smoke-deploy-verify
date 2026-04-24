"""Unit tests for the Config Change Set ORM model and Pydantic schemas."""

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401 - registers ORM models with Base
from ralph_ado.database import Base
from ralph_ado.models.change_set import ChangeSetORM
from ralph_ado.schemas.change_set import (
    ChangeSetCreate,
    ChangeSetEntryPoint,
    ChangeSetRead,
    ChangeSetStatus,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


# ---------------------------------------------------------------------------
# ORM round-trip
# ---------------------------------------------------------------------------

async def test_orm_roundtrip(async_session: AsyncSession):
    """Create a row, persist it, read it back, assert all values match."""
    row = ChangeSetORM(
        title="Add Story Points field",
        description="Adds a numeric story-points field to the Scrum WIT.",
        entry_point="prompt",
        requested_by="alice",
        change_payload={"field_name": "StoryPoints", "type": "integer"},
    )
    async_session.add(row)
    await async_session.flush()

    fetched = await async_session.get(ChangeSetORM, row.id)
    assert fetched is not None
    assert fetched.title == "Add Story Points field"
    assert fetched.description == "Adds a numeric story-points field to the Scrum WIT."
    assert fetched.status == "draft"
    assert fetched.entry_point == "prompt"
    assert fetched.requested_by == "alice"
    assert fetched.change_payload == {"field_name": "StoryPoints", "type": "integer"}
    assert fetched.created_at is not None
    assert fetched.updated_at is not None


async def test_orm_auto_uuid(async_session: AsyncSession):
    """Rows must receive a UUID id automatically when none is supplied."""
    row = ChangeSetORM(title="Auto UUID test", entry_point="pr")
    async_session.add(row)
    await async_session.flush()

    assert row.id is not None
    assert len(row.id) == 36  # standard UUID string length
    # Basic UUID format check: 8-4-4-4-12
    parts = row.id.split("-")
    assert len(parts) == 5


async def test_orm_default_status(async_session: AsyncSession):
    """Status must default to 'draft' when not supplied."""
    row = ChangeSetORM(title="Default status test", entry_point="pr")
    async_session.add(row)
    await async_session.flush()

    assert row.status == "draft"


# ---------------------------------------------------------------------------
# Pydantic schema validation
# ---------------------------------------------------------------------------

def test_create_schema_missing_title():
    """Missing required 'title' field must raise ValidationError."""
    with pytest.raises(ValidationError):
        ChangeSetCreate(entry_point="pr")  # type: ignore[call-arg]


def test_create_schema_missing_entry_point():
    """Missing required 'entry_point' field must raise ValidationError."""
    with pytest.raises(ValidationError):
        ChangeSetCreate(title="Test")  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# ORM to Pydantic
# ---------------------------------------------------------------------------

async def test_orm_to_pydantic(async_session: AsyncSession):
    """ChangeSetRead.model_validate(orm_instance) must work without manual mapping."""
    row = ChangeSetORM(
        title="ORM to Pydantic",
        entry_point="pr",
        requested_by="bob",
    )
    async_session.add(row)
    await async_session.flush()

    read = ChangeSetRead.model_validate(row)
    assert read.id == row.id
    assert read.title == "ORM to Pydantic"
    assert read.status == ChangeSetStatus.draft
    assert read.entry_point == ChangeSetEntryPoint.pr
    assert read.requested_by == "bob"
    assert read.created_at is not None
    assert read.updated_at is not None


# ---------------------------------------------------------------------------
# Status enum validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status", ["draft", "proposed", "approved", "applied", "rejected"])
def test_status_enum_valid(status: str):
    """All five status values must be accepted by the ChangeSetStatus enum."""
    val = ChangeSetStatus(status)
    assert val.value == status


def test_status_enum_invalid():
    """An unrecognized status value must raise ValueError."""
    with pytest.raises(ValueError):
        ChangeSetStatus("pending")


# ---------------------------------------------------------------------------
# Entry point enum validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("entry_point", ["pr", "prompt"])
def test_entry_point_enum_valid(entry_point: str):
    """Both 'pr' and 'prompt' must be accepted by the ChangeSetEntryPoint enum."""
    val = ChangeSetEntryPoint(entry_point)
    assert val.value == entry_point


def test_entry_point_enum_invalid():
    """An unrecognized entry_point value must raise ValueError."""
    with pytest.raises(ValueError):
        ChangeSetEntryPoint("api")
