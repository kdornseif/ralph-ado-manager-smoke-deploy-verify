"""Tests for the AI proposal engine and the /proposals/generate endpoint."""

from __future__ import annotations

import json

import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response

from ralph_ado.ai_engine import AIEngineError, generate_proposal
from ralph_ado.main import app
from ralph_ado.schemas.change_set import ChangeSetEntryPoint

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_VALID_LLM_JSON = {
    "title": "Add Risk Level field to Bug WIT",
    "description": (
        "Adds a picklist field 'Risk Level' (Low, Medium, High) to the Bug work item type"
        " in the Default Scrum process."
    ),
    "entry_point": "prompt",
    "requested_by": "alice",
    "affected_artifacts": ["Custom.RiskLevel", "Microsoft.VSTS.WorkItemTypes.Bug"],
    "change_payload": {
        "field_name": "Risk Level",
        "field_type": "picklist",
        "allowed_values": ["Low", "Medium", "High"],
        "wit": "Bug",
        "process": "Default Scrum",
    },
}

_VALID_LLM_RESPONSE = {
    "choices": [
        {
            "message": {
                "role": "assistant",
                "content": json.dumps(_VALID_LLM_JSON),
            }
        }
    ]
}


def _mock_settings(monkeypatch):
    monkeypatch.setattr("ralph_ado.ai_engine.settings.llm_api_key", "test-key")
    monkeypatch.setattr("ralph_ado.ai_engine.settings.llm_model", "gpt-test")
    monkeypatch.setattr("ralph_ado.ai_engine.settings.llm_base_url", "https://api.openai.com")


# ---------------------------------------------------------------------------
# Unit tests: generate_proposal()
# ---------------------------------------------------------------------------


async def test_generate_proposal_returns_valid_change_set(monkeypatch):
    """A well-formed LLM response is parsed into a ChangeSetCreate."""
    _mock_settings(monkeypatch)

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(200, json=_VALID_LLM_RESPONSE)
        )
        result = await generate_proposal("Add a Risk Level picklist field to Bug WITs.")

    assert result.title == "Add Risk Level field to Bug WIT"
    assert result.entry_point == ChangeSetEntryPoint.prompt
    assert result.change_payload is not None
    assert result.change_payload["field_name"] == "Risk Level"


async def test_generate_proposal_strips_code_fence(monkeypatch):
    """A response wrapped in ```json ... ``` fences is handled correctly."""
    _mock_settings(monkeypatch)

    fenced_content = f"```json\n{json.dumps(_VALID_LLM_JSON)}\n```"
    response_with_fence = {
        "choices": [{"message": {"role": "assistant", "content": fenced_content}}]
    }

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(200, json=response_with_fence)
        )
        result = await generate_proposal("Add a Risk Level picklist field.")

    assert result.title == "Add Risk Level field to Bug WIT"


async def test_generate_proposal_raises_on_malformed_json(monkeypatch):
    """An LLM response containing non-JSON text raises AIEngineError."""
    _mock_settings(monkeypatch)

    bad_response = {
        "choices": [{"message": {"role": "assistant", "content": "Sorry, I cannot help."}}]
    }

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(200, json=bad_response)
        )
        with pytest.raises(AIEngineError, match="not valid JSON"):
            await generate_proposal("Some prompt.")


async def test_generate_proposal_raises_on_http_error(monkeypatch):
    """An HTTP 401 from the LLM API raises AIEngineError."""
    _mock_settings(monkeypatch)

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(401, json={"error": "Unauthorized"})
        )
        with pytest.raises(AIEngineError, match="401"):
            await generate_proposal("Some prompt.")


async def test_generate_proposal_raises_when_no_api_key(monkeypatch):
    """Missing API key raises AIEngineError before making any HTTP call."""
    monkeypatch.setattr("ralph_ado.ai_engine.settings.llm_api_key", "")

    with pytest.raises(AIEngineError, match="LLM_API_KEY"):
        await generate_proposal("Some prompt.")


async def test_generate_proposal_injects_history(monkeypatch):
    """History list is forwarded to the LLM request messages."""
    _mock_settings(monkeypatch)

    captured: list[dict] = []

    async def _capture_request(request, **kwargs):
        body = json.loads(request.content)
        captured.append(body)
        return Response(200, json=_VALID_LLM_RESPONSE)

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(side_effect=_capture_request)
        await generate_proposal("Add a field.", history=[{"title": "Past change"}])

    messages = captured[0]["messages"]
    assert any("Past change" in m.get("content", "") for m in messages)


# ---------------------------------------------------------------------------
# Endpoint tests: POST /proposals/generate
# ---------------------------------------------------------------------------


@pytest.fixture
async def api_client():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    import ralph_ado.models  # noqa: F401 -- registers ORM metadata
    from ralph_ado.database import Base, get_db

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


async def test_proposals_generate_returns_200(api_client, monkeypatch):
    """POST /proposals/generate returns 200 with a valid ChangeSetCreate body."""
    draft = _VALID_LLM_JSON.copy()

    async def _mock_generate(prompt, history=None):
        from ralph_ado.schemas.change_set import ChangeSetCreate

        return ChangeSetCreate(**draft)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await api_client.post("/proposals/generate", json={"prompt": "Add Risk Level field."})
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Add Risk Level field to Bug WIT"
    assert body["entry_point"] == "prompt"
    assert body["change_payload"]["field_name"] == "Risk Level"


async def test_proposals_generate_returns_502_on_ai_error(api_client, monkeypatch):
    """POST /proposals/generate returns 502 when the AI engine raises AIEngineError."""

    async def _mock_generate_error(prompt, history=None):
        raise AIEngineError("LLM API returned 503: service unavailable")

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate_error)

    resp = await api_client.post("/proposals/generate", json={"prompt": "Any prompt."})
    assert resp.status_code == 502
    assert "503" in resp.json()["detail"]


async def test_proposals_generate_returns_422_on_missing_prompt(api_client):
    """POST /proposals/generate returns 422 when 'prompt' field is absent."""
    resp = await api_client.post("/proposals/generate", json={})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# affected_artifacts round-trip tests
# ---------------------------------------------------------------------------


async def test_generate_proposal_returns_affected_artifacts(monkeypatch):
    """LLM response with affected_artifacts is reflected in the returned ChangeSetCreate."""
    _mock_settings(monkeypatch)

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(200, json=_VALID_LLM_RESPONSE)
        )
        result = await generate_proposal("Add a Risk Level picklist field to Bug WITs.")

    assert result.affected_artifacts == [
        "Custom.RiskLevel",
        "Microsoft.VSTS.WorkItemTypes.Bug",
    ]


async def test_generate_proposal_empty_affected_artifacts(monkeypatch):
    """An empty affected_artifacts list from the LLM is preserved as an empty list."""
    _mock_settings(monkeypatch)

    payload = {**_VALID_LLM_JSON, "affected_artifacts": []}
    llm_resp = {"choices": [{"message": {"role": "assistant", "content": json.dumps(payload)}}]}

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(200, json=llm_resp)
        )
        result = await generate_proposal("Some vague change request.")

    assert result.affected_artifacts == []


async def test_generate_proposal_missing_affected_artifacts_defaults_none(monkeypatch):
    """When the LLM omits affected_artifacts entirely the field defaults to None."""
    _mock_settings(monkeypatch)

    payload = {k: v for k, v in _VALID_LLM_JSON.items() if k != "affected_artifacts"}
    llm_resp = {"choices": [{"message": {"role": "assistant", "content": json.dumps(payload)}}]}

    with respx.mock(base_url="https://api.openai.com") as mock_api:
        mock_api.post("/v1/chat/completions").mock(
            return_value=Response(200, json=llm_resp)
        )
        result = await generate_proposal("Some prompt without artifacts.")

    assert result.affected_artifacts is None


async def test_proposals_generate_endpoint_returns_affected_artifacts(api_client, monkeypatch):
    """POST /proposals/generate response body includes affected_artifacts from the draft."""

    async def _mock_generate(prompt, history=None):
        from ralph_ado.schemas.change_set import ChangeSetCreate

        return ChangeSetCreate(**_VALID_LLM_JSON)

    monkeypatch.setattr("ralph_ado.routers.proposals.generate_proposal", _mock_generate)

    resp = await api_client.post("/proposals/generate", json={"prompt": "Add Risk Level field."})
    assert resp.status_code == 200
    body = resp.json()
    assert body["affected_artifacts"] == [
        "Custom.RiskLevel",
        "Microsoft.VSTS.WorkItemTypes.Bug",
    ]
