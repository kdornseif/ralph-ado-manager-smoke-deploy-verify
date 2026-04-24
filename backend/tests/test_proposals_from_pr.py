"""Tests for POST /proposals/from-pr -- PR-based change set entry point."""

from __future__ import annotations

import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response

import ralph_ado.models  # noqa: F401 -- registers ORM models
from ralph_ado.ado_client import ADOClient, get_ado_client, parse_ado_pr_url
from ralph_ado.main import app

ORG = "https://dev.azure.com/myorg"
PR_URL = f"{ORG}/myproject/_git/myrepo/pullrequest/42"

_PR_RESPONSE = {
    "pullRequestId": 42,
    "title": "Add Story Points field to Bug WIT",
    "description": "This PR adds a numeric Story Points field via Terraform.",
    "sourceRefName": "refs/heads/feature/story-points",
    "targetRefName": "refs/heads/main",
    "repository": {"id": "repo-guid", "name": "myrepo"},
}

_PR_API_URL = f"{ORG}/myproject/_apis/git/repositories/myrepo/pullRequests/42"


# ---------------------------------------------------------------------------
# parse_ado_pr_url unit tests (no HTTP needed)
# ---------------------------------------------------------------------------


def test_parse_valid_pr_url():
    org, project, repo, pr_id = parse_ado_pr_url(PR_URL)
    assert org == "myorg"
    assert project == "myproject"
    assert repo == "myrepo"
    assert pr_id == 42


def test_parse_pr_url_plural_pullrequests():
    url = f"{ORG}/myproject/_git/myrepo/pullrequests/7"
    org, project, repo, pr_id = parse_ado_pr_url(url)
    assert pr_id == 7


def test_parse_invalid_url_raises():
    with pytest.raises(ValueError, match="Invalid ADO PR URL"):
        parse_ado_pr_url("https://dev.azure.com/org/project/not-a-git-url/42")


def test_parse_non_integer_pr_id_raises():
    with pytest.raises(ValueError, match="PR ID must be an integer"):
        parse_ado_pr_url(f"{ORG}/myproject/_git/myrepo/pullrequest/abc")


# ---------------------------------------------------------------------------
# Shared test client fixture (no DB needed for from-pr endpoint)
# ---------------------------------------------------------------------------


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ---------------------------------------------------------------------------
# POST /proposals/from-pr happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_from_pr_happy_path(client):
    respx.get(_PR_API_URL).mock(return_value=Response(200, json=_PR_RESPONSE))

    def _override():
        return ADOClient(org_url=ORG, pat="fake-pat")

    app.dependency_overrides[get_ado_client] = _override
    try:
        resp = await client.post("/proposals/from-pr", json={"pr_url": PR_URL})
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == _PR_RESPONSE["title"]
    assert body["description"] == _PR_RESPONSE["description"]
    assert body["entry_point"] == "pr"
    assert body["requested_by"] == "pr-import"
    assert body["status"] == "draft"
    assert "created_at" in body and "updated_at" in body
    payload = body["change_payload"]
    assert payload["pr_url"] == PR_URL
    assert payload["source_branch"] == _PR_RESPONSE["sourceRefName"]
    assert payload["target_branch"] == _PR_RESPONSE["targetRefName"]
    assert payload["repository"] == "myrepo"


# ---------------------------------------------------------------------------
# Invalid PR URL -> 400
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_from_pr_invalid_url_returns_400(client):
    def _override():
        return ADOClient(org_url=ORG, pat="fake-pat")

    app.dependency_overrides[get_ado_client] = _override
    try:
        resp = await client.post(
            "/proposals/from-pr",
            json={"pr_url": "https://dev.azure.com/org/proj/not-a-pr"},
        )
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 400
    assert "Invalid ADO PR URL" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# ADO API error -> 502
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_from_pr_ado_error_returns_502(client):
    respx.get(_PR_API_URL).mock(return_value=Response(404, text="Not found"))

    def _override():
        return ADOClient(org_url=ORG, pat="fake-pat")

    app.dependency_overrides[get_ado_client] = _override
    try:
        resp = await client.post("/proposals/from-pr", json={"pr_url": PR_URL})
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 502


# ---------------------------------------------------------------------------
# PR with empty description -> fallback description used
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_from_pr_empty_description_uses_fallback(client):
    pr_no_desc = {**_PR_RESPONSE, "description": None}
    respx.get(_PR_API_URL).mock(return_value=Response(200, json=pr_no_desc))

    def _override():
        return ADOClient(org_url=ORG, pat="fake-pat")

    app.dependency_overrides[get_ado_client] = _override
    try:
        resp = await client.post("/proposals/from-pr", json={"pr_url": PR_URL})
    finally:
        app.dependency_overrides.pop(get_ado_client, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["description"] == "Auto-generated from PR #42"
    assert body["entry_point"] == "pr"
    assert body["status"] == "draft"


@pytest.mark.asyncio
async def test_from_pr_missing_credentials_returns_422(client):
    # Do not override ADO client; default settings are empty in tests -> 422
    resp = await client.post("/proposals/from-pr", json={"pr_url": PR_URL})
    assert resp.status_code == 422
