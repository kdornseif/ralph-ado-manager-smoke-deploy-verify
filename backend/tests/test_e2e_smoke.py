"""End-to-end smoke tests for the full Config Change Set lifecycle.

Exercises the complete pipeline in a single async test:
  generate draft -> create as proposed -> read -> approve -> apply

All external dependencies (LLM, ADO API) are mocked so no live connections
are required.
"""

from __future__ import annotations

from typing import Any

import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401 -- registers ORM models
from ralph_ado.ado_client import ADOClient, get_ado_client
from ralph_ado.database import Base, get_db
from ralph_ado.main import app

ORG = "https://dev.azure.com/smoke-org"
PAT = "smoke-pat"

# ---------------------------------------------------------------------------
# Deterministic LLM draft returned by the mocked generate_proposal
# ---------------------------------------------------------------------------

_DRAFT_PAYLOAD: dict[str, Any] = {
    "title": "Add Story Points field to Bug WIT",
    "description": "Adds a numeric Story Points field to the Bug work item type.",
    "entry_point": "prompt",
    "requested_by": "smoke-tester",
    "change_payload": {
        "action": "create_field",
        "process_id": "proc-smoke",
        "wit_ref_name": "Microsoft.VSTS.WorkItemTypes.Bug",
        "field": {
            "referenceName": "Custom.StoryPoints",
            "name": "Story Points",
            "type": "integer",
            "required": False,
        },
    },
}

_ADO_FIELD_RESPONSE: dict[str, Any] = {
    "referenceName": "Custom.StoryPoints",
    "name": "Story Points",
    "type": "integer",
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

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
    """AsyncClient backed by an isolated in-memory database."""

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


# ---------------------------------------------------------------------------
# E2E: full change set lifecycle
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@respx.mock
async def test_full_change_set_lifecycle(client, monkeypatch):
    """Generate -> Create -> Read -> Approve -> Apply (full happy path)."""

    # -- Mock the LLM so generate returns a deterministic draft ---------
    from ralph_ado.schemas.change_set import ChangeSetCreate

    async def _mock_generate(prompt: str, history=None):
        return ChangeSetCreate(**_DRAFT_PAYLOAD)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    # -- Mock the ADO API call made during apply -------------------------
    respx.post(
        f"{ORG}/_apis/process/processes/proc-smoke/workItemTypes"
        "/Microsoft.VSTS.WorkItemTypes.Bug/fields"
    ).mock(return_value=Response(200, json=_ADO_FIELD_RESPONSE))

    def _override_ado_client():
        return ADOClient(org_url=ORG, pat=PAT)

    app.dependency_overrides[get_ado_client] = _override_ado_client

    try:
        # Step 1: generate a draft proposal
        gen_resp = await client.post(
            "/proposals/generate",
            json={"prompt": "Add a Story Points field to the Bug work item type"},
        )
        assert gen_resp.status_code == 200
        draft = gen_resp.json()
        assert draft["title"] == _DRAFT_PAYLOAD["title"]
        assert "change_payload" in draft

        # Step 2: save the draft as a proposed change set
        create_body = {
            "title": draft["title"],
            "description": draft.get("description"),
            "entry_point": draft.get("entry_point", "prompt"),
            "requested_by": draft.get("requested_by"),
            "change_payload": draft.get("change_payload"),
        }
        create_resp = await client.post("/change-sets", json=create_body)
        assert create_resp.status_code == 201
        created = create_resp.json()
        cs_id = created["id"]
        assert created["status"] == "draft"
        assert created["title"] == _DRAFT_PAYLOAD["title"]

        # Advance to proposed
        prop_resp = await client.patch(
            f"/change-sets/{cs_id}/status", json={"status": "proposed"}
        )
        assert prop_resp.status_code == 200
        assert prop_resp.json()["status"] == "proposed"

        # Step 3: read back the change set
        get_resp = await client.get(f"/change-sets/{cs_id}")
        assert get_resp.status_code == 200
        fetched = get_resp.json()
        assert fetched["id"] == cs_id
        assert fetched["status"] == "proposed"

        # Step 4: approve
        approve_resp = await client.patch(
            f"/change-sets/{cs_id}/status", json={"status": "approved"}
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["status"] == "approved"

        # Step 5: apply to sandbox
        apply_resp = await client.post(f"/change-sets/{cs_id}/apply")
        assert apply_resp.status_code == 200
        applied = apply_resp.json()
        assert applied["status"] == "applied"
        assert applied["change_payload"]["apply_result"]["success"] is True

        # Confirm status persisted
        final_resp = await client.get(f"/change-sets/{cs_id}")
        assert final_resp.status_code == 200
        assert final_resp.json()["status"] == "applied"

    finally:
        app.dependency_overrides.pop(get_ado_client, None)


# ---------------------------------------------------------------------------
# E2E: catalog history is injected when matching records exist
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_prompt_with_catalog_history_injects_context(client, db_session, monkeypatch):
    """generate_proposal receives history when matching approved records exist."""

    # Seed two applied change sets that share keywords with the prompt
    for i in range(2):
        cs = (
            await client.post(
                "/change-sets",
                json={
                    "title": f"Add story points field variant {i}",
                    "description": "Numeric field for story points on the Bug WIT.",
                    "entry_point": "prompt",
                    "requested_by": "alice",
                    "change_payload": {"action": "create_field"},
                },
            )
        ).json()
        await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "approved"})
        await client.patch(f"/change-sets/{cs['id']}/status", json={"status": "applied"})

    captured: list[Any] = []

    from ralph_ado.schemas.change_set import ChangeSetCreate

    async def _mock_generate(prompt: str, history=None):
        captured.append(history)
        return ChangeSetCreate(**_DRAFT_PAYLOAD)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await client.post(
        "/proposals/generate",
        json={"prompt": "add story points field to work item"},
    )
    assert resp.status_code == 200
    assert len(captured) == 1
    assert captured[0] is not None, "History should be injected when matching records exist"
    assert len(captured[0]) >= 1
    titles = [h["title"] for h in captured[0]]
    assert any("story points" in t.lower() for t in titles)


# ---------------------------------------------------------------------------
# Edge case: apply on non-approved change set returns 409
# ---------------------------------------------------------------------------

async def test_apply_non_approved_returns_409(client):
    """Attempting to apply a draft change set must return HTTP 409."""
    created = (
        await client.post(
            "/change-sets",
            json={
                "title": "Draft change set",
                "description": "Not yet approved.",
                "entry_point": "prompt",
                "requested_by": "tester",
                "change_payload": {"action": "create_field"},
            },
        )
    ).json()

    resp = await client.post(f"/change-sets/{created['id']}/apply")
    assert resp.status_code == 409
    assert "approved" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# Edge case: generate with empty catalog returns a valid draft (no history)
# ---------------------------------------------------------------------------

async def test_generate_with_empty_catalog_succeeds(client, monkeypatch):
    """When the catalog is empty, the proposal endpoint returns a 200 draft."""
    from ralph_ado.schemas.change_set import ChangeSetCreate

    async def _mock_generate(prompt: str, history=None):
        assert history is None, "history should be None when catalog is empty"
        return ChangeSetCreate(**_DRAFT_PAYLOAD)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await client.post(
        "/proposals/generate",
        json={"prompt": "something completely novel with no history"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "title" in body
    assert "change_payload" in body
