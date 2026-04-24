"""Integration tests for the /change-sets REST API endpoints."""

import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ralph_ado.models  # noqa: F401
from ralph_ado.database import Base, get_db
from ralph_ado.main import app

ORG = "https://dev.azure.com/test-org"
PAT = "fake-pat-value"

# ---------------------------------------------------------------------------
# Per-test in-memory database fixture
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
# Helper
# ---------------------------------------------------------------------------

def _change_set_payload(**overrides) -> dict:
    base = {
        "title": "Add Story Points field",
        "description": "Adds a numeric story-points field to the Scrum WIT.",
        "entry_point": "prompt",
        "requested_by": "alice",
        "change_payload": {"field_name": "StoryPoints", "type": "integer"},
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# POST /change-sets
# ---------------------------------------------------------------------------

async def test_create_change_set_returns_201(client):
    resp = await client.post("/change-sets", json=_change_set_payload())
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "draft"
    # UUID format: 8-4-4-4-12
    parts = body["id"].split("-")
    assert len(parts) == 5
    assert body["title"] == "Add Story Points field"


async def test_create_change_set_missing_required_field(client):
    resp = await client.post("/change-sets", json={"entry_point": "pr"})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /change-sets
# ---------------------------------------------------------------------------

async def test_list_change_sets_returns_created_entry(client):
    await client.post("/change-sets", json=_change_set_payload())
    resp = await client.get("/change-sets")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["title"] == "Add Story Points field"


async def test_list_change_sets_filter_by_status_draft(client):
    await client.post("/change-sets", json=_change_set_payload())
    resp = await client.get("/change-sets", params={"status": "draft"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1


async def test_list_change_sets_filter_by_status_proposed_empty(client):
    await client.post("/change-sets", json=_change_set_payload())
    resp = await client.get("/change-sets", params={"status": "proposed"})
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_change_sets_fulltext_search_title(client):
    await client.post("/change-sets", json=_change_set_payload(title="Add Velocity metric"))
    await client.post("/change-sets", json=_change_set_payload(title="Remove old field"))
    resp = await client.get("/change-sets", params={"q": "velocity"})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert "Velocity" in results[0]["title"]


async def test_list_change_sets_fulltext_search_description(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(title="Generic", description="Contains sprint planning details"),
    )
    await client.post(
        "/change-sets",
        json=_change_set_payload(title="Other", description="Unrelated content"),
    )
    resp = await client.get("/change-sets", params={"q": "SPRINT"})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["title"] == "Generic"


async def test_list_change_sets_ordered_by_created_at_desc(client):
    r1 = await client.post("/change-sets", json=_change_set_payload(title="First"))
    r2 = await client.post("/change-sets", json=_change_set_payload(title="Second"))
    assert r1.status_code == 201
    assert r2.status_code == 201
    resp = await client.get("/change-sets")
    items = resp.json()
    assert len(items) == 2
    # Most recent first (Second was created after First)
    assert items[0]["title"] == "Second"
    assert items[1]["title"] == "First"


# ---------------------------------------------------------------------------
# GET /change-sets/{id}
# ---------------------------------------------------------------------------

async def test_get_change_set_by_id(client):
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    resp = await client.get(f"/change-sets/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]


async def test_get_change_set_not_found(client):
    resp = await client.get("/change-sets/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


# ---------------------------------------------------------------------------
# PATCH /change-sets/{id}/status
# ---------------------------------------------------------------------------

async def test_patch_status_updates_correctly(client):
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    resp = await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "proposed"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "proposed"
    assert body["updated_at"] is not None


async def test_patch_status_invalid_value(client):
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    resp = await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "invalid"}
    )
    assert resp.status_code == 422


async def test_patch_status_not_found(client):
    resp = await client.patch(
        "/change-sets/00000000-0000-0000-0000-000000000000/status",
        json={"status": "proposed"},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


async def test_patch_status_then_list_filter(client):
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    await client.patch(f"/change-sets/{created['id']}/status", json={"status": "approved"})
    resp = await client.get("/change-sets", params={"status": "approved"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["status"] == "approved"


# ---------------------------------------------------------------------------
# POST /change-sets/{id}/apply
# ---------------------------------------------------------------------------

def _approved_field_payload(**overrides) -> dict:
    base = {
        "title": "Add Custom Priority field",
        "description": "Adds a custom priority integer field.",
        "entry_point": "prompt",
        "requested_by": "bob",
        "change_payload": {
            "action": "create_field",
            "process_id": "proc-abc",
            "wit_ref_name": "Microsoft.VSTS.WorkItemTypes.Bug",
            "field": {
                "referenceName": "Custom.Priority",
                "name": "Priority",
                "type": "integer",
                "required": False,
            },
        },
    }
    base.update(overrides)
    return base


async def test_apply_returns_404_for_missing_change_set(client):
    resp = await client.post("/change-sets/00000000-0000-0000-0000-000000000000/apply")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


async def test_apply_returns_409_when_not_approved(client):
    created = (await client.post("/change-sets", json=_approved_field_payload())).json()
    # Status is "draft" by default
    resp = await client.post(f"/change-sets/{created['id']}/apply")
    assert resp.status_code == 409
    assert "approved" in resp.json()["detail"]


async def test_apply_returns_422_for_unsupported_action(client):
    bad_payload = _approved_field_payload(
        change_payload={"action": "unsupported_action"}
    )
    created = (await client.post("/change-sets", json=bad_payload)).json()
    await client.patch(f"/change-sets/{created['id']}/status", json={"status": "approved"})
    resp = await client.post(f"/change-sets/{created['id']}/apply")
    assert resp.status_code == 422
    assert "Unsupported" in resp.json()["detail"]


async def test_apply_returns_422_for_missing_action_key(client):
    no_action_payload = _approved_field_payload(
        change_payload={"field_name": "StoryPoints"}
    )
    created = (await client.post("/change-sets", json=no_action_payload)).json()
    await client.patch(f"/change-sets/{created['id']}/status", json={"status": "approved"})
    resp = await client.post(f"/change-sets/{created['id']}/apply")
    assert resp.status_code == 422


@pytest.mark.asyncio
@respx.mock
async def test_apply_create_field_success(client):
    import respx

    proc_id = "proc-abc"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"
    ado_resp = {"referenceName": "Custom.Priority", "name": "Priority", "type": "integer"}
    respx.post(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(200, json=ado_resp))

    from ralph_ado.ado_client import ADOClient as _ADOClient
    from ralph_ado.ado_client import get_ado_client

    def override_client():
        return _ADOClient(org_url=ORG, pat=PAT)

    app.dependency_overrides[get_ado_client] = override_client

    try:
        created = (await client.post("/change-sets", json=_approved_field_payload())).json()
        await client.patch(f"/change-sets/{created['id']}/status", json={"status": "approved"})
        resp = await client.post(f"/change-sets/{created['id']}/apply")
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "applied"
    assert body["change_payload"]["apply_result"]["success"] is True
    assert body["change_payload"]["apply_result"]["ado_response"] == ado_resp


@pytest.mark.asyncio
@respx.mock
async def test_apply_create_field_ado_failure_sets_rejected(client):
    import respx

    proc_id = "proc-abc"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"
    respx.post(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(400, json={"message": "Bad field name"}))

    from ralph_ado.ado_client import ADOClient as _ADOClient
    from ralph_ado.ado_client import get_ado_client

    def override_client():
        return _ADOClient(org_url=ORG, pat=PAT)

    app.dependency_overrides[get_ado_client] = override_client

    try:
        created = (await client.post("/change-sets", json=_approved_field_payload())).json()
        await client.patch(f"/change-sets/{created['id']}/status", json={"status": "approved"})
        resp = await client.post(f"/change-sets/{created['id']}/apply")
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"
    assert body["change_payload"]["apply_result"]["success"] is False
    assert "400" in body["change_payload"]["apply_result"]["error"]


@pytest.mark.asyncio
@respx.mock
async def test_apply_create_work_item_type_success(client):
    import respx

    proc_id = "proc-abc"
    ado_resp = {"referenceName": "Custom.Feature", "name": "Feature"}
    respx.post(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes"
    ).mock(return_value=Response(200, json=ado_resp))

    from ralph_ado.ado_client import ADOClient as _ADOClient
    from ralph_ado.ado_client import get_ado_client

    def override_client():
        return _ADOClient(org_url=ORG, pat=PAT)

    app.dependency_overrides[get_ado_client] = override_client

    wit_payload = _approved_field_payload(
        change_payload={
            "action": "create_work_item_type",
            "process_id": proc_id,
            "wit": {
                "name": "Feature",
                "color": "009CCC",
                "icon": "icon_airplane",
                "isDisabled": False,
            },
        }
    )

    try:
        created = (await client.post("/change-sets", json=wit_payload)).json()
        await client.patch(f"/change-sets/{created['id']}/status", json={"status": "approved"})
        resp = await client.post(f"/change-sets/{created['id']}/apply")
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "applied"
    assert body["change_payload"]["apply_result"]["success"] is True


# ---------------------------------------------------------------------------
# GET /change-sets  --  artifact and entry_point filters
# ---------------------------------------------------------------------------

async def test_list_change_sets_filter_by_artifact_match(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(
            title="Add Story Points",
            affected_artifacts=["Custom.StoryPoints", "Microsoft.VSTS.WorkItemTypes.Bug"],
        ),
    )
    await client.post(
        "/change-sets",
        json=_change_set_payload(title="Unrelated change"),
    )
    resp = await client.get("/change-sets", params={"artifact": "Custom.StoryPoints"})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["title"] == "Add Story Points"


async def test_list_change_sets_filter_by_artifact_case_insensitive(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(
            title="Add Bug field",
            affected_artifacts=["Microsoft.VSTS.WorkItemTypes.Bug"],
        ),
    )
    resp = await client.get("/change-sets", params={"artifact": "microsoft.vsts"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1


async def test_list_change_sets_filter_by_artifact_no_match(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(affected_artifacts=["Custom.StoryPoints"]),
    )
    resp = await client.get("/change-sets", params={"artifact": "Custom.Velocity"})
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_change_sets_filter_by_entry_point_prompt(client):
    await client.post("/change-sets", json=_change_set_payload(entry_point="prompt"))
    await client.post("/change-sets", json=_change_set_payload(entry_point="pr"))
    resp = await client.get("/change-sets", params={"entry_point": "prompt"})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["entry_point"] == "prompt"


async def test_list_change_sets_filter_by_entry_point_pr(client):
    await client.post("/change-sets", json=_change_set_payload(entry_point="prompt"))
    await client.post("/change-sets", json=_change_set_payload(entry_point="pr"))
    resp = await client.get("/change-sets", params={"entry_point": "pr"})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["entry_point"] == "pr"


# ---------------------------------------------------------------------------
# GET /change-sets/by-artifact
# ---------------------------------------------------------------------------

async def test_by_artifact_returns_matching_change_sets(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(
            title="Add Risk field",
            affected_artifacts=["Custom.RiskLevel", "Microsoft.VSTS.WorkItemTypes.Bug"],
        ),
    )
    await client.post(
        "/change-sets",
        json=_change_set_payload(title="No artifact change"),
    )
    resp = await client.get("/change-sets/by-artifact", params={"artifact": "Custom.RiskLevel"})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["title"] == "Add Risk field"


async def test_by_artifact_case_insensitive_match(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(
            title="Add Bug WIT",
            affected_artifacts=["Microsoft.VSTS.WorkItemTypes.Bug"],
        ),
    )
    resp = await client.get("/change-sets/by-artifact", params={"artifact": "MICROSOFT.VSTS"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1


async def test_by_artifact_no_match_returns_empty_list(client):
    await client.post(
        "/change-sets",
        json=_change_set_payload(affected_artifacts=["Custom.StoryPoints"]),
    )
    resp = await client.get(
        "/change-sets/by-artifact", params={"artifact": "Custom.DoesNotExist"}
    )
    assert resp.status_code == 200
    assert resp.json() == []


async def test_by_artifact_ordered_newest_first(client):
    r1 = await client.post(
        "/change-sets",
        json=_change_set_payload(title="First", affected_artifacts=["Custom.Field"]),
    )
    r2 = await client.post(
        "/change-sets",
        json=_change_set_payload(title="Second", affected_artifacts=["Custom.Field"]),
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    resp = await client.get("/change-sets/by-artifact", params={"artifact": "Custom.Field"})
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 2
    assert items[0]["title"] == "Second"
    assert items[1]["title"] == "First"


async def test_by_artifact_missing_param_returns_422(client):
    resp = await client.get("/change-sets/by-artifact")
    assert resp.status_code == 422


async def test_by_artifact_empty_param_returns_422(client):
    resp = await client.get("/change-sets/by-artifact", params={"artifact": ""})
    assert resp.status_code == 422


async def test_by_artifact_limit_param_respected(client):
    for i in range(5):
        await client.post(
            "/change-sets",
            json=_change_set_payload(
                title=f"Change {i}", affected_artifacts=["Custom.Field"]
            ),
        )
    resp = await client.get(
        "/change-sets/by-artifact", params={"artifact": "Custom.Field", "limit": 3}
    )
    assert resp.status_code == 200
    assert len(resp.json()) == 3


# ---------------------------------------------------------------------------
# POST /change-sets/{id}/terraform-apply
# ---------------------------------------------------------------------------


async def test_terraform_apply_returns_404_for_missing_change_set(client):
    resp = await client.post(
        "/change-sets/00000000-0000-0000-0000-000000000000/terraform-apply"
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


async def test_terraform_apply_returns_409_when_not_approved(client):
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    # Status is "draft" by default
    resp = await client.post(f"/change-sets/{created['id']}/terraform-apply")
    assert resp.status_code == 409
    assert "approved" in resp.json()["detail"]


async def test_terraform_apply_returns_409_when_proposed(client):
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "proposed"}
    )
    resp = await client.post(f"/change-sets/{created['id']}/terraform-apply")
    assert resp.status_code == 409
    assert "approved" in resp.json()["detail"]


async def test_terraform_apply_success_transitions_to_applied(client):
    """A successful terraform apply records output and transitions to 'applied'."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformApplyResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    fake_result = TerraformApplyResult(
        success=True,
        exit_code=0,
        stdout="Apply complete! Resources: 1 added.",
        stderr="",
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_apply",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-apply")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert "Apply complete" in body["apply_output"]
    assert body["error"] is None

    # Verify status and payload were persisted
    detail = (await client.get(f"/change-sets/{created['id']}")).json()
    assert detail["status"] == "applied"
    assert detail["change_payload"]["terraform_apply_result"]["success"] is True
    assert "Apply complete" in detail["change_payload"]["terraform_apply_result"]["stdout"]


async def test_terraform_apply_failure_keeps_approved_status(client):
    """A failed terraform apply records the error but leaves status as 'approved'."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformApplyResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    fake_result = TerraformApplyResult(
        success=False,
        exit_code=1,
        stdout="",
        stderr="Error: cannot apply. Provider error.",
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_apply",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-apply")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert "Provider error" in body["error"]

    # Status must remain "approved" on IaC failure
    detail = (await client.get(f"/change-sets/{created['id']}")).json()
    assert detail["status"] == "approved"
    assert detail["change_payload"]["terraform_apply_result"]["success"] is False
    assert "Provider error" in detail["change_payload"]["terraform_apply_result"]["stderr"]


async def test_terraform_apply_not_available_returns_200_with_error(client):
    """When terraform binary is missing the endpoint returns HTTP 200 with success=false."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformNotAvailableError

    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_apply",
        new=AsyncMock(side_effect=TerraformNotAvailableError("terraform not found")),
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-apply")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert "terraform not found" in body["error"]

    # Status should not change when terraform is unavailable
    detail = (await client.get(f"/change-sets/{created['id']}")).json()
    assert detail["status"] == "approved"


async def test_terraform_apply_with_create_field_payload_builds_tfvars(client):
    """Verify that a create_field payload is converted into a var-file for run_apply."""
    from unittest.mock import patch

    from ralph_ado.terraform_runner import TerraformApplyResult

    cs_payload = _approved_field_payload()
    created = (await client.post("/change-sets", json=cs_payload)).json()
    await client.patch(
        f"/change-sets/{created['id']}/status", json={"status": "approved"}
    )

    captured_var_files: list = []

    async def fake_run_apply(self, var_file_path=None, auto_approve=True):
        captured_var_files.append(var_file_path)
        return TerraformApplyResult(
            success=True, exit_code=0, stdout="Apply complete!", stderr=""
        )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_apply",
        new=fake_run_apply,
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-apply")

    assert resp.status_code == 200
    # A var-file should have been passed (not None) since the payload has a known action
    assert captured_var_files[0] is not None


# ---------------------------------------------------------------------------
# POST /change-sets/{id}/terraform-import
# ---------------------------------------------------------------------------


def _import_payload(**overrides) -> dict:
    """Change set payload with the keys required by terraform-import."""
    base = {
        "title": "Import existing WIT into Terraform state",
        "description": "Reconciles an existing ADO work item type with Terraform.",
        "entry_point": "prompt",
        "requested_by": "charlie",
        "change_payload": {
            "terraform_resource_address": "azuredevops_workitemtype.my_wit",
            "terraform_resource_id": "Custom.MyWit",
        },
    }
    base.update(overrides)
    return base


async def test_terraform_import_returns_404_for_missing_change_set(client):
    resp = await client.post(
        "/change-sets/00000000-0000-0000-0000-000000000000/terraform-import"
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


async def test_terraform_import_returns_422_when_payload_missing_keys(client):
    """When terraform_resource_address or terraform_resource_id is absent, return 422."""
    created = (await client.post("/change-sets", json=_change_set_payload())).json()
    resp = await client.post(f"/change-sets/{created['id']}/terraform-import")
    assert resp.status_code == 422
    assert "terraform_resource_address" in resp.json()["detail"]


async def test_terraform_import_returns_422_when_resource_address_empty(client):
    payload = _import_payload()
    payload["change_payload"]["terraform_resource_address"] = ""
    created = (await client.post("/change-sets", json=payload)).json()
    resp = await client.post(f"/change-sets/{created['id']}/terraform-import")
    assert resp.status_code == 422


async def test_terraform_import_success_records_result(client):
    """A successful terraform import records the output in change_payload."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformApplyResult

    created = (await client.post("/change-sets", json=_import_payload())).json()

    fake_result = TerraformApplyResult(
        success=True,
        exit_code=0,
        stdout="Import successful! azuredevops_workitemtype.my_wit imported.",
        stderr="",
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_import",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-import")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert "Import successful" in body["import_output"]
    assert body["error"] is None

    detail = (await client.get(f"/change-sets/{created['id']}")).json()
    assert detail["change_payload"]["terraform_import_result"]["success"] is True
    assert "Import successful" in detail["change_payload"]["terraform_import_result"]["stdout"]


async def test_terraform_import_failure_records_error(client):
    """A failed terraform import records the error output and returns success=False."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformApplyResult

    created = (await client.post("/change-sets", json=_import_payload())).json()

    fake_result = TerraformApplyResult(
        success=False,
        exit_code=1,
        stdout="",
        stderr="Error: resource not found in provider.",
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_import",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-import")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert "resource not found" in body["error"]

    detail = (await client.get(f"/change-sets/{created['id']}")).json()
    assert detail["change_payload"]["terraform_import_result"]["success"] is False
    assert "resource not found" in detail["change_payload"]["terraform_import_result"]["stderr"]


async def test_terraform_import_not_available_returns_200_with_error(client):
    """When terraform binary is missing the import endpoint returns HTTP 200 with success=false."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformNotAvailableError

    created = (await client.post("/change-sets", json=_import_payload())).json()

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_import",
        new=AsyncMock(side_effect=TerraformNotAvailableError("terraform not found")),
    ):
        resp = await client.post(f"/change-sets/{created['id']}/terraform-import")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert "terraform not found" in body["error"]


# ---------------------------------------------------------------------------
# GET /change-sets/{id}/terraform-drift
# ---------------------------------------------------------------------------

# Sample newline-delimited JSON lines returned by terraform plan -json.
_DRIFT_LINE_UPDATE = (
    '{"@level":"info","@message":"azuredevops_workitemtype.my_wit will be updated",'
    '"@type":"planned_change","change":{"action":"update",'
    '"resource":{"addr":"azuredevops_workitemtype.my_wit","module":""},'
    '"before":{"name":"OldName"},"after":{"name":"NewName"}}}'
)
_DRIFT_LINE_NO_OP = (
    '{"@level":"info","@message":"azuredevops_workitemtype.stable has no changes",'
    '"@type":"planned_change","change":{"action":"no-op",'
    '"resource":{"addr":"azuredevops_workitemtype.stable","module":""},'
    '"before":null,"after":null}}'
)


async def test_terraform_drift_returns_404_for_missing_change_set(client):
    resp = await client.get(
        "/change-sets/00000000-0000-0000-0000-000000000000/terraform-drift"
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Change set not found"


async def test_terraform_drift_no_drift_returns_empty_resources(client):
    """When no planned_change lines are present, has_drift is False and resources is empty."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformPlanResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()

    fake_result = TerraformPlanResult(
        success=True,
        exit_code=0,
        stdout='{"@level":"info","@message":"No changes.","@type":"summary"}',
        stderr="",
        has_changes=False,
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_plan_json",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.get(f"/change-sets/{created['id']}/terraform-drift")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["has_drift"] is False
    assert body["resources"] == []
    assert body["error"] is None


async def test_terraform_drift_detects_update_resource(client):
    """When a planned_change with action=update is present, has_drift is True."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformPlanResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()

    fake_result = TerraformPlanResult(
        success=True,
        exit_code=2,
        stdout=_DRIFT_LINE_UPDATE,
        stderr="",
        has_changes=True,
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_plan_json",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.get(f"/change-sets/{created['id']}/terraform-drift")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["has_drift"] is True
    assert len(body["resources"]) == 1
    assert body["resources"][0]["address"] == "azuredevops_workitemtype.my_wit"
    assert body["resources"][0]["action"] == "update"


async def test_terraform_drift_skips_noop_resources(client):
    """Resources with action=no-op do not set has_drift=True."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformPlanResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()

    fake_result = TerraformPlanResult(
        success=True,
        exit_code=0,
        stdout=_DRIFT_LINE_NO_OP,
        stderr="",
        has_changes=False,
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_plan_json",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.get(f"/change-sets/{created['id']}/terraform-drift")

    assert resp.status_code == 200
    body = resp.json()
    assert body["has_drift"] is False
    assert len(body["resources"]) == 1
    assert body["resources"][0]["action"] == "no-op"


async def test_terraform_drift_plan_failure_returns_success_false(client):
    """When terraform plan -json exits with an error, success is False."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformPlanResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()

    fake_result = TerraformPlanResult(
        success=False,
        exit_code=1,
        stdout="",
        stderr="Error: provider configuration not found.",
        has_changes=False,
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_plan_json",
        new=AsyncMock(return_value=fake_result),
    ):
        resp = await client.get(f"/change-sets/{created['id']}/terraform-drift")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["has_drift"] is False
    assert "provider configuration" in body["error"]


async def test_terraform_drift_not_available_returns_200_with_error(client):
    """When terraform binary is missing, drift endpoint returns HTTP 200 with success=false."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformNotAvailableError

    created = (await client.post("/change-sets", json=_change_set_payload())).json()

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_plan_json",
        new=AsyncMock(side_effect=TerraformNotAvailableError("terraform not found")),
    ):
        resp = await client.get(f"/change-sets/{created['id']}/terraform-drift")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["has_drift"] is False
    assert "terraform not found" in body["error"]


async def test_terraform_drift_persists_result_to_change_payload(client):
    """Drift result is written to change_payload and retrievable via GET."""
    from unittest.mock import AsyncMock, patch

    from ralph_ado.terraform_runner import TerraformPlanResult

    created = (await client.post("/change-sets", json=_change_set_payload())).json()

    fake_result = TerraformPlanResult(
        success=True,
        exit_code=2,
        stdout=_DRIFT_LINE_UPDATE,
        stderr="",
        has_changes=True,
    )

    with patch(
        "ralph_ado.terraform_runner.TerraformRunner.run_plan_json",
        new=AsyncMock(return_value=fake_result),
    ):
        await client.get(f"/change-sets/{created['id']}/terraform-drift")

    detail = (await client.get(f"/change-sets/{created['id']}")).json()
    drift_result = detail["change_payload"]["terraform_drift_result"]
    assert drift_result["has_drift"] is True
    assert len(drift_result["resources"]) == 1
    assert drift_result["resources"][0]["address"] == "azuredevops_workitemtype.my_wit"
