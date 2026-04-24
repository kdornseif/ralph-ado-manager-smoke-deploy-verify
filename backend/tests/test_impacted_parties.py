"""Tests for GET/PATCH /change-sets/{id}/impacted-parties endpoints.

Uses an in-memory SQLite database and mocks the ADO client to avoid real
ADO API calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401 -- registers ORM metadata
from ralph_ado.ado_client import get_ado_client
from ralph_ado.database import Base, get_db
from ralph_ado.impacted_parties import invalidate_cache
from ralph_ado.main import app


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def clear_impacted_parties_cache():
    """Ensure the org-scan TTL cache is cleared before every test."""
    invalidate_cache()
    yield
    invalidate_cache()


@pytest.fixture
async def api_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_ado_client, None)
    await engine.dispose()


def _mock_ado_client(projects=None, processes=None, wits=None, fields=None):
    """Build an async mock ADO client with configurable return values."""
    client = AsyncMock()
    client.get_projects.return_value = projects or []
    client.get_processes.return_value = processes or []
    client.get_work_item_types.return_value = wits or []
    client.get_fields.return_value = fields or []
    return client


async def _create_change_set(
    client: AsyncClient,
    affected_artifacts: list[str] | None = None,
) -> dict:
    body = {
        "title": "Test change set",
        "entry_point": "prompt",
        "affected_artifacts": affected_artifacts or [],
    }
    resp = await client.post("/change-sets", json=body)
    assert resp.status_code == 201
    return resp.json()


# ---------------------------------------------------------------------------
# GET /change-sets/{id}/impacted-parties
# ---------------------------------------------------------------------------


async def test_get_impacted_parties_returns_404_for_unknown_id(api_client):
    resp = await api_client.get("/change-sets/nonexistent/impacted-parties")
    assert resp.status_code == 404


async def test_get_impacted_parties_empty_artifacts_returns_no_matches(api_client):
    mock_ado = _mock_ado_client()
    app.dependency_overrides[get_ado_client] = lambda: mock_ado

    cs = await _create_change_set(api_client, affected_artifacts=[])
    resp = await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")
    assert resp.status_code == 200
    body = resp.json()
    assert body["matches"] == []
    assert body["manual_overrides"] == []
    assert body["change_set_id"] == cs["id"]


async def test_get_impacted_parties_scans_ado_on_first_call(api_client):
    mock_ado = _mock_ado_client(
        processes=[{"typeId": "proc-1", "name": "Agile"}],
        wits=[{"referenceName": "Agile.Bug", "name": "Bug"}],
        fields=[
            {
                "referenceName": "Custom.Priority",
                "name": "Priority",
            }
        ],
    )
    app.dependency_overrides[get_ado_client] = lambda: mock_ado

    cs = await _create_change_set(api_client, affected_artifacts=["Custom.Priority"])
    resp = await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")
    assert resp.status_code == 200
    body = resp.json()
    assert body["cached"] is False
    assert body["scanned_at"] is not None
    assert len(body["matches"]) >= 1
    assert any("Priority" in m["evidence"] for m in body["matches"])


async def test_get_impacted_parties_returns_cached_on_second_call(api_client):
    mock_ado = _mock_ado_client(
        processes=[{"typeId": "proc-1", "name": "Scrum"}],
        wits=[{"referenceName": "Scrum.Task", "name": "Task"}],
        fields=[{"referenceName": "Custom.StoryPoints", "name": "StoryPoints"}],
    )
    app.dependency_overrides[get_ado_client] = lambda: mock_ado

    cs = await _create_change_set(api_client, affected_artifacts=["Custom.StoryPoints"])

    # First call -- fresh scan
    resp1 = await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")
    assert resp1.status_code == 200
    assert resp1.json()["cached"] is False

    # Second call -- should use cache (no refresh param)
    resp2 = await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")
    assert resp2.status_code == 200
    assert resp2.json()["cached"] is True


async def test_get_impacted_parties_refresh_forces_new_scan(api_client):
    mock_ado = _mock_ado_client(
        processes=[{"typeId": "proc-1", "name": "Scrum"}],
        fields=[{"referenceName": "Custom.StoryPoints", "name": "StoryPoints"}],
    )
    app.dependency_overrides[get_ado_client] = lambda: mock_ado

    cs = await _create_change_set(api_client, affected_artifacts=["Custom.StoryPoints"])
    await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")

    resp = await api_client.get(
        f"/change-sets/{cs['id']}/impacted-parties", params={"refresh": "true"}
    )
    assert resp.status_code == 200
    assert resp.json()["cached"] is False


async def test_get_impacted_parties_returns_503_on_ado_error(api_client):
    failing_ado = AsyncMock()
    failing_ado.get_projects.side_effect = RuntimeError("ADO org unreachable")
    failing_ado.get_processes.side_effect = RuntimeError("ADO org unreachable")
    app.dependency_overrides[get_ado_client] = lambda: failing_ado

    cs = await _create_change_set(api_client, affected_artifacts=["Custom.Field"])
    resp = await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")
    assert resp.status_code == 503
    assert "ADO org scan failed" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# PATCH /change-sets/{id}/impacted-parties
# ---------------------------------------------------------------------------


async def test_patch_impacted_parties_returns_404_for_unknown_id(api_client):
    resp = await api_client.patch(
        "/change-sets/nonexistent/impacted-parties",
        json={"overrides": []},
    )
    assert resp.status_code == 404


async def test_patch_impacted_parties_adds_manual_overrides(api_client):
    cs = await _create_change_set(api_client, affected_artifacts=["Custom.Field"])

    override = {
        "project": "MyProject",
        "team": "Team Alpha",
        "artifact_type": "field",
        "artifact_name": "Custom.Field",
        "evidence": "manual override",
    }
    resp = await api_client.patch(
        f"/change-sets/{cs['id']}/impacted-parties",
        json={"overrides": [override]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["manual_overrides"]) == 1
    assert body["manual_overrides"][0]["project"] == "MyProject"
    assert body["manual_overrides"][0]["team"] == "Team Alpha"


async def test_patch_impacted_parties_replaces_previous_overrides(api_client):
    cs = await _create_change_set(api_client, affected_artifacts=["Custom.Field"])

    first_override = {
        "project": "ProjectA",
        "team": None,
        "artifact_type": "field",
        "artifact_name": "Custom.Field",
        "evidence": "first manual override",
    }
    await api_client.patch(
        f"/change-sets/{cs['id']}/impacted-parties",
        json={"overrides": [first_override]},
    )

    second_override = {
        "project": "ProjectB",
        "team": None,
        "artifact_type": "field",
        "artifact_name": "Custom.Field",
        "evidence": "second manual override",
    }
    resp = await api_client.patch(
        f"/change-sets/{cs['id']}/impacted-parties",
        json={"overrides": [second_override]},
    )
    assert resp.status_code == 200
    overrides = resp.json()["manual_overrides"]
    assert len(overrides) == 1
    assert overrides[0]["project"] == "ProjectB"


async def test_patch_impacted_parties_preserves_auto_detected_matches(api_client):
    mock_ado = _mock_ado_client(
        processes=[{"typeId": "proc-1", "name": "Scrum"}],
        wits=[{"referenceName": "Scrum.UserStory", "name": "User Story"}],
        fields=[{"referenceName": "Custom.StoryPoints", "name": "StoryPoints"}],
    )
    app.dependency_overrides[get_ado_client] = lambda: mock_ado

    cs = await _create_change_set(api_client, affected_artifacts=["Custom.StoryPoints"])
    # Seed auto-detected matches by calling GET first
    await api_client.get(f"/change-sets/{cs['id']}/impacted-parties")

    override = {
        "project": "ManualProject",
        "team": None,
        "artifact_type": "field",
        "artifact_name": "Custom.StoryPoints",
        "evidence": "manual",
    }
    resp = await api_client.patch(
        f"/change-sets/{cs['id']}/impacted-parties",
        json={"overrides": [override]},
    )
    assert resp.status_code == 200
    body = resp.json()
    # Auto-detected matches should still be present
    assert len(body["matches"]) >= 1
    # Manual override should also be present
    assert len(body["manual_overrides"]) == 1
    assert body["manual_overrides"][0]["project"] == "ManualProject"


async def test_patch_impacted_parties_empty_overrides_clears_previous(api_client):
    cs = await _create_change_set(api_client, affected_artifacts=["Custom.Field"])

    override = {
        "project": "OldProject",
        "team": None,
        "artifact_type": "field",
        "artifact_name": "Custom.Field",
        "evidence": "old",
    }
    await api_client.patch(
        f"/change-sets/{cs['id']}/impacted-parties",
        json={"overrides": [override]},
    )

    resp = await api_client.patch(
        f"/change-sets/{cs['id']}/impacted-parties",
        json={"overrides": []},
    )
    assert resp.status_code == 200
    assert resp.json()["manual_overrides"] == []
