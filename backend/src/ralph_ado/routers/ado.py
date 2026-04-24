import asyncio
import base64

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ralph_ado.ado_client import ADOClient, get_ado_client

router = APIRouter(prefix="/ado", tags=["ado"])

_NOT_CONFIGURED = HTTPException(status_code=424, detail="ADO credentials not configured.")


def _check_configured(client: ADOClient) -> None:
    """Raise HTTP 424 if org URL or PAT are not set."""
    if not client.org_url:
        raise _NOT_CONFIGURED
    raw_auth = client._client.headers.get("Authorization", "")
    encoded = raw_auth.removeprefix("Basic ")
    try:
        decoded = base64.b64decode(encoded).decode()
        _, pat = decoded.split(":", 1)
    except Exception:
        raise _NOT_CONFIGURED
    if not pat:
        raise _NOT_CONFIGURED


class TestConnectionRequest(BaseModel):
    org_url: str
    pat: str


@router.post("/test-connection")
async def test_connection(body: TestConnectionRequest):
    """Test ADO credentials supplied directly by the caller (used by the UI settings screen)."""
    client = ADOClient(org_url=body.org_url, pat=body.pat)
    try:
        projects, processes = await asyncio.gather(
            client.get_projects(), client.get_processes()
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        await client.aclose()
    return {"projects": projects, "processes": processes}


@router.get("/org-info")
async def org_info(client: ADOClient = Depends(get_ado_client)):
    _check_configured(client)
    projects, processes = await asyncio.gather(
        client.get_projects(), client.get_processes()
    )
    return {"projects": projects, "processes": processes}


@router.get("/processes/{process_id}/work-item-types")
async def work_item_types(process_id: str, client: ADOClient = Depends(get_ado_client)):
    _check_configured(client)
    return await client.get_work_item_types(process_id)


@router.get("/processes/{process_id}/work-item-types/{wit_ref_name:path}/fields")
async def wit_fields(
    process_id: str,
    wit_ref_name: str,
    client: ADOClient = Depends(get_ado_client),
):
    _check_configured(client)
    return await client.get_fields(process_id, wit_ref_name)
