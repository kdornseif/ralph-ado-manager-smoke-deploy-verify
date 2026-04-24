"""Tests for historical context retrieval in the proposals router.

Covers:
- Approved/applied change sets matching prompt keywords are fetched and injected.
- Empty catalog results in a call with no history.
- Keyword matching is case-insensitive.
- Only approved/applied rows are included; draft/proposed/rejected are excluded.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401 -- registers ORM models
from ralph_ado.database import Base, get_db
from ralph_ado.main import app
from ralph_ado.routers.proposals import _fetch_relevant_history

# ---------------------------------------------------------------------------
# Shared fixture: in-memory DB + HTTP client
# ---------------------------------------------------------------------------

_VALID_LLM_JSON: dict[str, Any] = {
    "title": "Add Risk Level field to Bug WIT",
    "description": "Adds a picklist field Risk Level to the Bug work item type.",
    "entry_point": "prompt",
    "requested_by": "alice",
    "affected_artifacts": ["Custom.RiskLevel", "Microsoft.VSTS.WorkItemTypes.Bug"],
    "change_payload": {
        "action": "create_field",
        "process_id": "proc-1",
        "wit_ref_name": "Microsoft.VSTS.WorkItemTypes.Bug",
        "field": {
            "referenceName": "Custom.RiskLevel",
            "name": "Risk Level",
            "type": "string",
            "required": False,
            "defaultValue": "",
        },
    },
}


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def client(db_session):
    """AsyncClient with the app wired to the in-memory test database."""

    async def override_get_db():
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.pop(get_db, None)


def _make_change_set(**overrides) -> dict:
    base = {
        "title": "Add Story Points field",
        "description": "Adds a numeric story-points field to the Scrum WIT.",
        "entry_point": "prompt",
        "requested_by": "alice",
        "change_payload": {"action": "create_field", "field_name": "StoryPoints"},
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Unit tests for _fetch_relevant_history()
# ---------------------------------------------------------------------------


async def test_fetch_history_returns_approved_match(db_session, client):
    """Approved change sets whose title overlaps with the prompt are returned."""
    # Create and approve a change set via the API
    created = (
        await client.post("/change-sets", json=_make_change_set(title="Add story points field"))
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("add story points", db_session)
    assert len(history) == 1
    assert history[0]["title"] == "Add story points field"
    assert history[0]["status"] == "approved"


async def test_fetch_history_returns_applied_match(db_session, client):
    """Applied change sets matching the prompt are also returned."""
    created = (
        await client.post("/change-sets", json=_make_change_set(title="Add sprint velocity metric"))
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "applied"}
    )

    history = await _fetch_relevant_history("sprint velocity", db_session)
    assert len(history) == 1
    assert history[0]["status"] == "applied"


async def test_fetch_history_empty_catalog(db_session):
    """When no change sets exist, an empty list is returned."""
    history = await _fetch_relevant_history("add a field", db_session)
    assert history == []


async def test_fetch_history_no_keyword_overlap(db_session, client):
    """Approved change sets that don't match the prompt are not returned."""
    created = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Completely unrelated change",
                description="A change with no overlapping terms.",
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("add story points field", db_session)
    assert history == []


async def test_fetch_history_case_insensitive(db_session, client):
    """Keyword matching is case-insensitive."""
    created = (
        await client.post("/change-sets", json=_make_change_set(title="ADD STORY POINTS"))
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("story points", db_session)
    assert len(history) == 1


async def test_fetch_history_excludes_non_approved_statuses(db_session, client):
    """Draft, proposed, and rejected change sets are not included in history."""
    for status in ("draft", "proposed", "rejected"):
        cs = (
            await client.post(
                "/change-sets", json=_make_change_set(title=f"Sprint field {status}")
            )
        ).json()
        if status != "draft":
            await client.patch(
                f"/change-sets/{cs['id']}/status", json={"status": status}
            )

    history = await _fetch_relevant_history("sprint field", db_session)
    assert history == []


async def test_fetch_history_limits_to_five_results(db_session, client):
    """At most 5 change sets are returned even if more match."""
    for i in range(7):
        cs = (
            await client.post(
                "/change-sets", json=_make_change_set(title=f"Add sprint field {i}")
            )
        ).json()
        await client.patch(
            f"/change-sets/{cs['id']}/status", json={"status": "approved"}
        )

    history = await _fetch_relevant_history("sprint field", db_session)
    assert len(history) == 5


async def test_fetch_history_description_match(db_session, client):
    """Change sets are matched on description as well as title."""
    created = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Unrelated title",
                description="Contains sprint planning information",
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("sprint planning", db_session)
    assert len(history) == 1
    assert history[0]["description"] == "Contains sprint planning information"


async def test_fetch_history_returns_expected_keys(db_session, client):
    """Each history dict contains exactly the expected keys for LLM context."""
    created = (
        await client.post("/change-sets", json=_make_change_set(title="Add priority field"))
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("priority field", db_session)
    assert len(history) == 1
    keys = set(history[0].keys())
    assert keys == {"id", "title", "description", "status", "change_payload", "affected_artifacts"}


# ---------------------------------------------------------------------------
# Endpoint integration tests: POST /proposals/generate with history injection
# ---------------------------------------------------------------------------


async def test_proposals_generate_passes_history_when_catalog_has_match(
    client, db_session, monkeypatch
):
    """When a matching approved change set exists, history is passed to generate_proposal."""
    # Seed an approved change set matching the prompt
    cs = (
        await client.post(
            "/change-sets",
            json=_make_change_set(title="Add story points field to Scrum WIT"),
        )
    ).json()
    await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "approved"})

    captured: list[Any] = []

    async def _mock_generate(prompt: str, history=None):
        captured.append(history)
        from ralph_ado.schemas.change_set import ChangeSetCreate
        return ChangeSetCreate(**_VALID_LLM_JSON)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await client.post(
        "/proposals/generate",
        json={"prompt": "add story points to the scrum process"},
    )
    assert resp.status_code == 200
    assert len(captured) == 1
    assert captured[0] is not None
    assert len(captured[0]) >= 1
    titles = [h["title"] for h in captured[0]]
    assert any("story points" in t.lower() for t in titles)


async def test_proposals_generate_passes_no_history_for_empty_catalog(
    client, monkeypatch
):
    """When the catalog is empty, generate_proposal is called with history=None."""
    captured: list[Any] = []

    async def _mock_generate(prompt: str, history=None):
        captured.append(history)
        from ralph_ado.schemas.change_set import ChangeSetCreate
        return ChangeSetCreate(**_VALID_LLM_JSON)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await client.post(
        "/proposals/generate",
        json={"prompt": "add a totally new field"},
    )
    assert resp.status_code == 200
    assert captured[0] is None


async def test_proposals_generate_excludes_draft_from_history(
    client, db_session, monkeypatch
):
    """Draft change sets are not included in injected history."""
    # Draft -- NOT promoted
    await client.post(
        "/change-sets",
        json=_make_change_set(title="Add priority field draft"),
    )

    captured: list[Any] = []

    async def _mock_generate(prompt: str, history=None):
        captured.append(history)
        from ralph_ado.schemas.change_set import ChangeSetCreate
        return ChangeSetCreate(**_VALID_LLM_JSON)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await client.post(
        "/proposals/generate",
        json={"prompt": "add priority field"},
    )
    assert resp.status_code == 200
    assert captured[0] is None


# ---------------------------------------------------------------------------
# New tests: artifact candidate extraction and artifact-aware history matching
# ---------------------------------------------------------------------------


async def test_fetch_history_artifact_match_no_text_overlap(db_session, client):
    """A change set matched only via affected_artifacts is returned even when the
    title and description share no keywords with the prompt."""
    created = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Unrelated configuration update",
                description="A routine housekeeping change.",
                affected_artifacts=["Custom.StoryPoints"],
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("add Custom.StoryPoints field", db_session)
    assert len(history) == 1
    assert history[0]["affected_artifacts"] == ["Custom.StoryPoints"]


async def test_fetch_history_artifact_match_ranked_before_text_match(db_session, client):
    """Rows matching on affected_artifacts appear before rows matched only by text."""
    # Text-only match: title contains the keyword but no affected_artifacts entry
    text_cs = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Add Custom.RiskLevel workaround",
                description="Text match only.",
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{text_cs['id']}/status", json={"status": "approved"}
    )

    # Artifact match: title is generic but affected_artifacts contains the token
    art_cs = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Generic field change",
                description="No token overlap with prompt.",
                affected_artifacts=["Custom.RiskLevel"],
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{art_cs['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("add Custom.RiskLevel to process", db_session)
    assert len(history) >= 2
    # Artifact-matched row must appear first
    assert history[0]["id"] == art_cs["id"]


async def test_fetch_history_artifact_match_case_insensitive(db_session, client):
    """Artifact matching is case-insensitive."""
    created = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Unrelated title",
                description="No text overlap.",
                affected_artifacts=["Microsoft.VSTS.WorkItemTypes.Bug"],
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history(
        "modify MICROSOFT.VSTS.WorkItemTypes.Bug definition", db_session
    )
    assert len(history) == 1


async def test_fetch_history_no_artifact_candidates_unchanged_behaviour(db_session, client):
    """Prompts with no dot-notation tokens use text-only matching as before."""
    created = (
        await client.post(
            "/change-sets",
            json=_make_change_set(title="Add sprint velocity metric"),
        )
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("sprint velocity", db_session)
    assert len(history) == 1
    assert "sprint" in history[0]["title"].lower()


async def test_fetch_history_affected_artifacts_included_in_result(db_session, client):
    """The affected_artifacts key is present in every returned history dict."""
    created = (
        await client.post(
            "/change-sets",
            json=_make_change_set(
                title="Add priority field",
                affected_artifacts=["Custom.Priority"],
            ),
        )
    ).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    history = await _fetch_relevant_history("priority field", db_session)
    assert len(history) == 1
    assert "affected_artifacts" in history[0]
    assert history[0]["affected_artifacts"] == ["Custom.Priority"]
