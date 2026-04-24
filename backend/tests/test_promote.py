"""Tests for POST /change-sets/{id}/promote endpoint."""

from unittest.mock import patch

import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401
from ralph_ado.ado_client import ADOClient
from ralph_ado.database import Base, get_db
from ralph_ado.main import app

PROD_ORG = "https://dev.azure.com/prod-org"
PROD_PAT = "fake-prod-pat"
SANDBOX_ORG = "https://dev.azure.com/sandbox-org"
SANDBOX_PAT = "fake-sandbox-pat"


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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _field_payload(**overrides) -> dict:
    base = {
        "title": "Add Story Points field",
        "description": "Adds a numeric story-points field to the Scrum WIT.",
        "entry_point": "prompt",
        "requested_by": "alice",
        "change_payload": {
            "action": "create_field",
            "process_id": "proc-prod",
            "wit_ref_name": "Microsoft.VSTS.WorkItemTypes.Bug",
            "field": {
                "referenceName": "Custom.StoryPoints",
                "name": "Story Points",
                "type": "integer",
                "required": False,
            },
        },
    }
    base.update(overrides)
    return base


def _wit_payload(**overrides) -> dict:
    base = {
        "title": "Add Feature WIT",
        "description": "Adds a Feature work item type.",
        "entry_point": "prompt",
        "requested_by": "bob",
        "change_payload": {
            "action": "create_work_item_type",
            "process_id": "proc-prod",
            "wit": {
                "name": "Feature",
                "color": "009CCC",
                "icon": "icon_airplane",
                "isDisabled": False,
            },
        },
    }
    base.update(overrides)
    return base


async def _create_applied_change_set(client, payload: dict) -> dict:
    """Create a change set and set its status directly to 'applied'."""
    created = (await client.post("/change-sets", json=payload)).json()
    cs_id = created["id"]
    await client.patch(f"/change-sets/{cs_id}/status", json={"status": "applied"})
    resp = await client.get(f"/change-sets/{cs_id}")
    return resp.json()


# ---------------------------------------------------------------------------
# 404 - change set not found
# ---------------------------------------------------------------------------


async def test_promote_returns_404_for_missing_change_set(client):
    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(
            "/change-sets/00000000-0000-0000-0000-000000000000/promote"
        )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


# ---------------------------------------------------------------------------
# 409 - wrong status guard
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["draft", "proposed", "approved", "rejected", "promoted"])
async def test_promote_returns_409_when_not_applied(client, status):
    created = (await client.post("/change-sets", json=_field_payload())).json()
    cs_id = created["id"]
    await client.patch(f"/change-sets/{cs_id}/status", json={"status": status})

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 409
    assert "applied" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# 503 - missing production credentials
# ---------------------------------------------------------------------------


async def test_promote_returns_503_when_prod_credentials_missing(client):
    cs = await _create_applied_change_set(client, _field_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.side_effect = ValueError(
            "Production ADO credentials are not configured."
        )
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 503
    detail = resp.json()["detail"].lower()
    assert "credentials" in detail or "configured" in detail


async def test_promote_does_not_mutate_status_on_503(client):
    """Status must remain 'applied' when production credentials are missing."""
    cs = await _create_applied_change_set(client, _field_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.side_effect = ValueError(
            "Production ADO credentials are not configured."
        )
        await client.post(f"/change-sets/{cs_id}/promote")

    check = (await client.get(f"/change-sets/{cs_id}")).json()
    assert check["status"] == "applied"
    assert check["promoted_at"] is None


# ---------------------------------------------------------------------------
# 422 - unsupported action in payload
# ---------------------------------------------------------------------------


async def test_promote_returns_422_for_unsupported_action(client):
    bad_payload = _field_payload(change_payload={"action": "delete_everything"})
    cs = await _create_applied_change_set(client, bad_payload)
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 422
    assert "Unsupported" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# Happy path - create_field promoted successfully
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_promote_create_field_happy_path(client):
    proc_id = "proc-prod"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"
    ado_resp = {"referenceName": "Custom.StoryPoints", "name": "Story Points", "type": "integer"}

    respx.post(
        f"{PROD_ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(200, json=ado_resp))

    cs = await _create_applied_change_set(client, _field_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "promoted"
    assert body["promoted_at"] is not None
    assert body["change_payload"]["promote_result"]["success"] is True
    assert body["change_payload"]["promote_result"]["ado_response"] == ado_resp


# ---------------------------------------------------------------------------
# Happy path - create_work_item_type promoted successfully
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_promote_create_work_item_type_happy_path(client):
    proc_id = "proc-prod"
    ado_resp = {"referenceName": "Custom.Feature", "name": "Feature"}

    respx.post(
        f"{PROD_ORG}/_apis/process/processes/{proc_id}/workItemTypes"
    ).mock(return_value=Response(200, json=ado_resp))

    cs = await _create_applied_change_set(client, _wit_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "promoted"
    assert body["promoted_at"] is not None
    assert body["change_payload"]["promote_result"]["success"] is True
    assert body["change_payload"]["promote_result"]["ado_response"] == ado_resp


# ---------------------------------------------------------------------------
# Production ADO client routing - correct org URL is used
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_promote_uses_production_org_not_sandbox(client):
    """Verify the promote endpoint calls the production org URL, not the sandbox URL."""
    proc_id = "proc-prod"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"

    prod_route = respx.post(
        f"{PROD_ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(200, json={"referenceName": "Custom.StoryPoints"}))

    # Ensure sandbox URL would 500 if accidentally called
    respx.post(
        f"{SANDBOX_ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(500, json={"message": "Should not call sandbox"}))

    cs = await _create_applied_change_set(client, _field_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 200
    assert prod_route.called, "Expected production org endpoint to be called"
    assert resp.json()["status"] == "promoted"


# ---------------------------------------------------------------------------
# ADO failure during promotion sets status to rejected
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_promote_ado_failure_sets_rejected(client):
    proc_id = "proc-prod"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"

    respx.post(
        f"{PROD_ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(400, json={"message": "Field already exists"}))

    cs = await _create_applied_change_set(client, _field_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        resp = await client.post(f"/change-sets/{cs_id}/promote")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert body["change_payload"]["promote_result"]["success"] is False
    assert "400" in body["change_payload"]["promote_result"]["error"]


# ---------------------------------------------------------------------------
# Idempotency guard - promoted change set cannot be promoted again
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_promote_cannot_promote_already_promoted(client):
    """A change set that is already 'promoted' must return 409."""
    proc_id = "proc-prod"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"

    respx.post(
        f"{PROD_ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(200, json={"referenceName": "Custom.StoryPoints"}))

    cs = await _create_applied_change_set(client, _field_payload())
    cs_id = cs["id"]

    with patch("ralph_ado.routers.change_sets.get_prod_ado_client") as mock_factory:
        mock_factory.return_value = ADOClient(org_url=PROD_ORG, pat=PROD_PAT)
        first = await client.post(f"/change-sets/{cs_id}/promote")
        assert first.status_code == 200
        assert first.json()["status"] == "promoted"

        # Attempt to promote again
        second = await client.post(f"/change-sets/{cs_id}/promote")

    assert second.status_code == 409
    assert "applied" in second.json()["detail"]
