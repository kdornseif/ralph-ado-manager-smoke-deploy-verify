import base64
from typing import Any
from urllib.parse import urlparse

import httpx

from ralph_ado.config import settings

_ADO_API_VERSION = "7.1"


def _make_auth_header(pat: str) -> str:
    token = base64.b64encode(f":{pat}".encode()).decode()
    return f"Basic {token}"


class ADOClient:
    def __init__(self, org_url: str, pat: str) -> None:
        self.org_url = org_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=f"{self.org_url}/_apis/",
            headers={
                "Authorization": _make_auth_header(pat),
                "Accept": "application/json",
            },
            timeout=30.0,
        )

    async def _get(self, path: str, **params: Any) -> Any:
        params.setdefault("api-version", _ADO_API_VERSION)
        response = await self._client.get(path, params=params)
        if not response.is_success:
            body = response.text[:500]
            raise RuntimeError(
                f"ADO API returned {response.status_code} for {path!r}: {body}"
            )
        return response.json()

    async def _post(self, path: str, body: Any, **params: Any) -> Any:
        params.setdefault("api-version", _ADO_API_VERSION)
        response = await self._client.post(path, json=body, params=params)
        if not response.is_success:
            text = response.text[:500]
            raise RuntimeError(
                f"ADO API returned {response.status_code} for POST {path!r}: {text}"
            )
        return response.json()

    async def get_projects(self) -> list[dict]:
        data = await self._get("projects")
        return data.get("value", [])

    async def get_processes(self) -> list[dict]:
        data = await self._get("process/processes")
        return data.get("value", [])

    async def get_work_item_types(self, process_id: str) -> list[dict]:
        data = await self._get(f"process/processes/{process_id}/workItemTypes")
        return data.get("value", [])

    async def get_fields(self, process_id: str, wit_ref_name: str) -> list[dict]:
        data = await self._get(
            f"process/processes/{process_id}/workItemTypes/{wit_ref_name}/fields"
        )
        return data.get("value", [])

    async def create_field(
        self, process_id: str, wit_ref_name: str, field_payload: dict
    ) -> dict:
        """Add a custom field to a work item type within a process.

        field_payload keys: referenceName, name, type, required, defaultValue (optional).
        Returns the created field object from ADO.
        """
        return await self._post(
            f"process/processes/{process_id}/workItemTypes/{wit_ref_name}/fields",
            body=field_payload,
        )

    async def create_work_item_type(
        self, process_id: str, wit_payload: dict
    ) -> dict:
        """Create a new work item type within a process.

        wit_payload keys: name, color (6-char hex, no #), icon, isDisabled.
        Returns the created WIT object from ADO.
        """
        return await self._post(
            f"process/processes/{process_id}/workItemTypes",
            body=wit_payload,
        )

    # ------------------------------------------------------------------
    # Git REST API helpers (project-scoped URLs)
    # ------------------------------------------------------------------

    async def _git_get(self, url: str, **params: Any) -> Any:
        """GET against a full ADO Git REST API URL."""
        params.setdefault("api-version", _ADO_API_VERSION)
        auth_header = self._client.headers["Authorization"]
        async with httpx.AsyncClient(
            headers={"Authorization": auth_header, "Accept": "application/json"},
            timeout=30.0,
        ) as tmp:
            response = await tmp.get(url, params=params)
        if not response.is_success:
            body = response.text[:500]
            raise RuntimeError(
                f"ADO Git API returned {response.status_code} for GET {url!r}: {body}"
            )
        return response.json()

    async def _git_post(self, url: str, body: Any, **params: Any) -> Any:
        """POST against a full ADO Git REST API URL."""
        params.setdefault("api-version", _ADO_API_VERSION)
        auth_header = self._client.headers["Authorization"]
        async with httpx.AsyncClient(
            headers={
                "Authorization": auth_header,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        ) as tmp:
            response = await tmp.post(url, json=body, params=params)
        if not response.is_success:
            text = response.text[:500]
            raise RuntimeError(
                f"ADO Git API returned {response.status_code} for POST {url!r}: {text}"
            )
        return response.json()

    async def get_repo_info(self, project: str, repo: str) -> dict:
        """Return repository metadata including the default branch name."""
        url = f"{self.org_url}/{project}/_apis/git/repositories/{repo}"
        return await self._git_get(url)

    async def get_branch_tip(self, project: str, repo: str, branch: str) -> str:
        """Return the tip commit SHA (objectId) for the given branch name.

        Parameters
        ----------
        branch:
            Short branch name without ``refs/heads/`` prefix (e.g. ``"main"``).

        Raises
        ------
        RuntimeError
            When the branch is not found in the repository.
        """
        url = f"{self.org_url}/{project}/_apis/git/repositories/{repo}/refs"
        data = await self._git_get(url, filter=f"heads/{branch}")
        refs = data.get("value", [])
        if not refs:
            raise RuntimeError(
                f"Branch {branch!r} not found in repository {repo!r} "
                f"(project {project!r})."
            )
        return refs[0]["objectId"]

    async def push_branch(self, project: str, repo: str, push_body: dict) -> dict:
        """Create a new branch and push commits.

        push_body must conform to the ADO Git pushes REST API shape:
        ``{ refUpdates, commits }`` where each commit contains ``changes``.
        """
        url = f"{self.org_url}/{project}/_apis/git/repositories/{repo}/pushes"
        return await self._git_post(url, push_body)

    async def create_git_pull_request(self, project: str, repo: str, pr_body: dict) -> dict:
        """Open a pull request in the specified Git repository.

        pr_body must contain at least ``sourceRefName``, ``targetRefName``,
        and ``title``.  Returns the created pull request object.
        """
        url = f"{self.org_url}/{project}/_apis/git/repositories/{repo}/pullrequests"
        return await self._git_post(url, pr_body)

    async def create_pull_request(self, project: str, repo: str, pr_body: dict) -> dict:
        """Compatibility alias for create_git_pull_request."""
        return await self.create_git_pull_request(project, repo, pr_body)

    async def get_pull_request(self, project: str, repo: str, pr_id: int) -> dict:
        """Fetch a pull request from the ADO Git REST API.

        Returns the full PR object; callers should expect at least: title,
        description, sourceRefName, targetRefName, and repository.name.
        """
        url = (
            f"{self.org_url}/{project}/_apis/git/repositories"
            f"/{repo}/pullRequests/{pr_id}"
        )
        auth_header = self._client.headers["Authorization"]
        async with httpx.AsyncClient(
            headers={"Authorization": auth_header, "Accept": "application/json"},
            timeout=30.0,
        ) as tmp:
            response = await tmp.get(url, params={"api-version": _ADO_API_VERSION})
        if not response.is_success:
            body = response.text[:500]
            raise RuntimeError(
                f"ADO API returned {response.status_code} for PR {pr_id}: {body}"
            )
        return response.json()

    async def aclose(self) -> None:
        await self._client.aclose()


def get_ado_client() -> ADOClient:
    return ADOClient(org_url=settings.ado_org_url, pat=settings.ado_pat)


def get_prod_ado_client() -> ADOClient:
    """Return an ADOClient configured for the production ADO organization.

    Raises ValueError if production credentials are not configured.
    """
    if not settings.ado_prod_org_url or not settings.ado_prod_pat:
        raise ValueError(
            "Production ADO credentials are not configured. "
            "Set ADO_PROD_ORG_URL and ADO_PROD_PAT environment variables."
        )
    return ADOClient(org_url=settings.ado_prod_org_url, pat=settings.ado_prod_pat)


def parse_ado_pr_url(url: str) -> tuple[str, str, str, int]:
    """Parse an ADO pull request URL into (org_name, project, repo, pr_id).

    Accepts URLs of the form:
        https://dev.azure.com/{org}/{project}/_git/{repo}/pullrequest/{pr_id}

    Raises ValueError if the URL does not match the expected shape.
    """
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    # Expected: [org, project, '_git', repo, 'pullrequest', pr_id]
    if (
        len(parts) < 6
        or parts[2] != "_git"
        or parts[4].lower() not in ("pullrequest", "pullrequests")
    ):
        raise ValueError(
            "Invalid ADO PR URL: expected "
            "https://dev.azure.com/{org}/{project}/_git/{repo}/pullrequest/{id}, "
            f"got: {url!r}"
        )
    try:
        pr_id = int(parts[5])
    except ValueError as exc:
        raise ValueError(f"PR ID must be an integer, got: {parts[5]!r}") from exc
    return parts[0], parts[1], parts[3], pr_id
