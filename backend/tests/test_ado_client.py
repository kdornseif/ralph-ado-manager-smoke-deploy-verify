import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response

from ralph_ado.ado_client import ADOClient
from ralph_ado.main import app

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ORG = "https://dev.azure.com/test-org"
PAT = "fake-pat-value"


def make_client(org_url: str = ORG, pat: str = PAT) -> ADOClient:
    return ADOClient(org_url=org_url, pat=pat)


# ---------------------------------------------------------------------------
# Unit tests: ADOClient methods
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_get_projects_returns_value_array():
    client = make_client()
    payload = {"value": [{"id": "p1", "name": "Project One"}], "count": 1}
    respx.get(f"{ORG}/_apis/projects").mock(return_value=Response(200, json=payload))

    result = await client.get_projects()

    assert result == payload["value"]
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_get_processes_returns_value_array():
    client = make_client()
    payload = {"value": [{"id": "proc1", "name": "Agile"}], "count": 1}
    respx.get(f"{ORG}/_apis/process/processes").mock(
        return_value=Response(200, json=payload)
    )

    result = await client.get_processes()

    assert result == payload["value"]
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_get_work_item_types_returns_value_array():
    client = make_client()
    proc_id = "proc-123"
    payload = {"value": [{"referenceName": "Microsoft.VSTS.WorkItemTypes.Bug"}], "count": 1}
    respx.get(f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes").mock(
        return_value=Response(200, json=payload)
    )

    result = await client.get_work_item_types(proc_id)

    assert result == payload["value"]
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_get_fields_returns_value_array():
    client = make_client()
    proc_id = "proc-123"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"
    payload = {"value": [{"referenceName": "System.Title"}], "count": 1}
    respx.get(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(200, json=payload))

    result = await client.get_fields(proc_id, wit_ref)

    assert result == payload["value"]
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_non_2xx_raises_runtime_error():
    client = make_client()
    respx.get(f"{ORG}/_apis/projects").mock(
        return_value=Response(401, json={"message": "Unauthorized"})
    )

    with pytest.raises(RuntimeError, match="401"):
        await client.get_projects()

    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_create_field_posts_to_correct_url():
    client = make_client()
    proc_id = "proc-123"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"
    field_body = {
        "referenceName": "Custom.Effort",
        "name": "Effort",
        "type": "integer",
        "required": False,
    }
    ado_resp = {**field_body, "id": "Custom.Effort"}
    respx.post(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(200, json=ado_resp))

    result = await client.create_field(proc_id, wit_ref, field_body)

    assert result == ado_resp
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_create_work_item_type_posts_to_correct_url():
    client = make_client()
    proc_id = "proc-123"
    wit_body = {"name": "Risk", "color": "FF0000", "icon": "icon_warning", "isDisabled": False}
    ado_resp = {**wit_body, "referenceName": "Custom.Risk"}
    respx.post(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes"
    ).mock(return_value=Response(200, json=ado_resp))

    result = await client.create_work_item_type(proc_id, wit_body)

    assert result == ado_resp
    await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_post_non_2xx_raises_runtime_error():
    client = make_client()
    proc_id = "proc-123"
    wit_ref = "Microsoft.VSTS.WorkItemTypes.Bug"
    respx.post(
        f"{ORG}/_apis/process/processes/{proc_id}/workItemTypes/{wit_ref}/fields"
    ).mock(return_value=Response(400, json={"message": "Invalid field"}))

    with pytest.raises(RuntimeError, match="400"):
        await client.create_field(proc_id, wit_ref, {})

    await client.aclose()


# ---------------------------------------------------------------------------
# Integration tests: FastAPI endpoints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_org_info_endpoint_returns_projects_and_processes():
    projects_payload = {"value": [{"id": "p1", "name": "Alpha"}], "count": 1}
    processes_payload = {"value": [{"id": "proc1", "name": "Agile"}], "count": 1}
    respx.get(f"{ORG}/_apis/projects").mock(
        return_value=Response(200, json=projects_payload)
    )
    respx.get(f"{ORG}/_apis/process/processes").mock(
        return_value=Response(200, json=processes_payload)
    )

    import os

    os.environ["ADO_ORG_URL"] = ORG
    os.environ["ADO_PAT"] = PAT

    # Override dependency to use our test credentials
    from ralph_ado.ado_client import ADOClient as _ADOClient

    def override_client():
        return _ADOClient(org_url=ORG, pat=PAT)

    from ralph_ado.ado_client import get_ado_client

    app.dependency_overrides[get_ado_client] = override_client

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/ado/org-info")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["projects"] == projects_payload["value"]
    assert body["processes"] == processes_payload["value"]


@pytest.mark.asyncio
async def test_org_info_returns_424_when_credentials_empty():
    from ralph_ado.ado_client import ADOClient as _ADOClient
    from ralph_ado.ado_client import get_ado_client

    def override_empty():
        return _ADOClient(org_url="", pat="")

    app.dependency_overrides[get_ado_client] = override_empty

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/ado/org-info")

    app.dependency_overrides.clear()

    assert response.status_code == 424
    assert response.json()["detail"] == "ADO credentials not configured."


@pytest.mark.asyncio
async def test_org_info_returns_424_when_pat_empty():
    from ralph_ado.ado_client import ADOClient as _ADOClient
    from ralph_ado.ado_client import get_ado_client

    def override_no_pat():
        return _ADOClient(org_url=ORG, pat="")

    app.dependency_overrides[get_ado_client] = override_no_pat

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/ado/org-info")

    app.dependency_overrides.clear()

    assert response.status_code == 424
    assert response.json()["detail"] == "ADO credentials not configured."
