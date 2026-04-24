"""Tests to verify ChangeSet.apply_status transitions during terraform-apply.

These tests monkeypatch the Terraform runner to simulate success, failure,
and terraform-not-available scenarios and assert the apply_status lifecycle
and persistence of terraform_apply_result in change_payload.
"""

from __future__ import annotations

import pytest
from types import SimpleNamespace
from httpx import ASGITransport, AsyncClient

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401 -- registers ORM metadata
from ralph_ado.database import Base, get_db
from ralph_ado.main import app
from ralph_ado.terraform_runner import TerraformApplyResult, TerraformNotAvailableError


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
    await engine.dispose()


async def _create_and_approve_change_set(client: AsyncClient) -> dict:
    # Create a minimal change set
    body = {
        "title": "Apply status test",
        "entry_point": "prompt",
    }
    resp = await client.post("/change-sets", json=body)
    assert resp.status_code == 201
    cs = resp.json()

    # Transition to 'approved'
    patch = {"status": "approved"}
    resp2 = await client.patch(f"/change-sets/{cs['id']}/status", json=patch)
    assert resp2.status_code == 200
    return cs


async def test_apply_status_success(api_client, monkeypatch):
    """apply_status should go idle->running->succeeded on a successful apply."""
    cs = await _create_and_approve_change_set(api_client)

    async def fake_run_apply(var_file_path=None, auto_approve=True):
        return TerraformApplyResult(success=True, exit_code=0, stdout="ok", stderr="")

    runner = SimpleNamespace(run_apply=fake_run_apply)
    monkeypatch.setattr("ralph_ado.routers.change_sets.get_terraform_runner", lambda: runner)

    resp = await api_client.post(f"/change-sets/{cs['id']}/terraform-apply")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    # Refresh and assert apply_status
    resp2 = await api_client.get(f"/change-sets/{cs['id']}")
    assert resp2.status_code == 200
    cs2 = resp2.json()
    assert cs2["apply_status"] == "succeeded"
    assert cs2["change_payload"]["terraform_apply_result"]["success"] is True


async def test_apply_status_failure(api_client, monkeypatch):
    """apply_status should go idle->running->failed when apply returns non-zero."""
    cs = await _create_and_approve_change_set(api_client)

    async def fake_run_apply(var_file_path=None, auto_approve=True):
        return TerraformApplyResult(success=False, exit_code=1, stdout="", stderr="err")

    runner = SimpleNamespace(run_apply=fake_run_apply)
    monkeypatch.setattr("ralph_ado.routers.change_sets.get_terraform_runner", lambda: runner)

    resp = await api_client.post(f"/change-sets/{cs['id']}/terraform-apply")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False

    resp2 = await api_client.get(f"/change-sets/{cs['id']}")
    assert resp2.status_code == 200
    cs2 = resp2.json()
    assert cs2["apply_status"] == "failed"
    assert cs2["change_payload"]["terraform_apply_result"]["success"] is False


async def test_apply_status_terraform_not_available(api_client, monkeypatch):
    """When Terraform is not available the endpoint should set apply_status to failed."""
    cs = await _create_and_approve_change_set(api_client)

    async def fake_run_apply(var_file_path=None, auto_approve=True):
        raise TerraformNotAvailableError("not found")

    runner = SimpleNamespace(run_apply=fake_run_apply)
    monkeypatch.setattr("ralph_ado.routers.change_sets.get_terraform_runner", lambda: runner)

    resp = await api_client.post(f"/change-sets/{cs['id']}/terraform-apply")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False

    resp2 = await api_client.get(f"/change-sets/{cs['id']}")
    assert resp2.status_code == 200
    cs2 = resp2.json()
    assert cs2["apply_status"] == "failed"
    # terraform_apply_result should be present and indicate failure/error when available
    assert cs2["change_payload"] is not None
