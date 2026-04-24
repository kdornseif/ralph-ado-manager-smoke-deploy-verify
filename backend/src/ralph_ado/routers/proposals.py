"""Router for AI-powered Config Change Set proposal generation."""

import base64
import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ralph_ado.ado_client import ADOClient, get_ado_client, parse_ado_pr_url
from ralph_ado.ai_engine import AIEngineError, generate_proposal
from ralph_ado.database import get_db
from ralph_ado.models.change_set import ChangeSetORM
from ralph_ado.schemas.change_set import (
    ChangeSetCreate,
    ChangeSetEntryPoint,
    ChangeSetRead,
    ChangeSetStatus,
)

router = APIRouter(prefix="/proposals", tags=["proposals"])

_HISTORY_STATUSES = ("approved", "applied")
_HISTORY_LIMIT = 5
_STOP_WORDS = frozenset(
    {
        "a", "an", "the", "and", "or", "of", "to", "in", "for", "on",
        "with", "from", "by", "is", "it", "at", "as", "be", "this", "that",
        "are", "was", "were", "has", "have", "had", "not", "but", "if",
    }
)
_MIN_KEYWORD_LEN = 3
_ARTIFACT_RE = re.compile(r"\b\w+\.\w[\w.]*\b")


def _extract_keywords(prompt: str) -> list[str]:
    """Return significant lowercase words from the prompt for catalog search.

    Filters out stop words and tokens shorter than _MIN_KEYWORD_LEN characters.
    Returns at most 8 keywords to keep queries focused.
    """
    tokens = prompt.lower().split()
    keywords = [
        t.strip(".,!?;:\"'()[]")
        for t in tokens
        if len(t) >= _MIN_KEYWORD_LEN and t.lower() not in _STOP_WORDS
    ]
    return keywords[:8]


def _extract_artifact_candidates(prompt: str) -> list[str]:
    """Return lowercase dot-notation tokens from the prompt as artifact candidates.

    Tokens matching the pattern 'Word.Word' (e.g. Custom.StoryPoints) are treated
    as canonical ADO artifact reference names for structured catalog matching.
    Returns at most 8 candidates.
    """
    return [m.group().lower() for m in _ARTIFACT_RE.finditer(prompt)][:8]


class ProposalRequest(BaseModel):
    prompt: str


class ProposalFromPrRequest(BaseModel):
    pr_url: str


async def _fetch_relevant_history(
    prompt: str, session: AsyncSession
) -> list[dict[str, Any]]:
    """Return up to _HISTORY_LIMIT approved/applied change sets relevant to the prompt.

    Uses a two-phase strategy:
    1. Artifact phase: match dot-notation tokens from the prompt against the
       affected_artifacts JSON column (case-insensitive substring).  These are
       considered structurally relevant and ranked first.
    2. Text phase: match significant keywords against title and description
       (case-insensitive), excluding rows already returned by the artifact phase.

    The two result sets are concatenated (artifact matches first) and truncated to
    _HISTORY_LIMIT.  Returns a lightweight dict containing only the fields useful
    to the LLM, including affected_artifacts for structural context.
    """
    keywords = _extract_keywords(prompt)
    artifact_candidates = _extract_artifact_candidates(prompt)

    if not keywords and not artifact_candidates:
        return []

    artifact_rows: list[ChangeSetORM] = []
    if artifact_candidates:
        art_conditions = [
            func.lower(cast(ChangeSetORM.affected_artifacts, String)).like(f"%{a}%")
            for a in artifact_candidates
        ]
        art_stmt = (
            select(ChangeSetORM)
            .where(ChangeSetORM.status.in_(_HISTORY_STATUSES))
            .where(or_(*art_conditions))
            .order_by(ChangeSetORM.created_at.desc())
            .limit(_HISTORY_LIMIT)
        )
        art_result = await session.execute(art_stmt)
        artifact_rows = list(art_result.scalars().all())

    text_rows: list[ChangeSetORM] = []
    if keywords:
        seen_ids = {row.id for row in artifact_rows}
        text_conditions = [
            func.lower(ChangeSetORM.title).like(f"%{kw}%")
            | func.lower(ChangeSetORM.description).like(f"%{kw}%")
            for kw in keywords
        ]
        text_stmt = (
            select(ChangeSetORM)
            .where(ChangeSetORM.status.in_(_HISTORY_STATUSES))
            .where(or_(*text_conditions))
            .order_by(ChangeSetORM.created_at.desc())
            .limit(_HISTORY_LIMIT)
        )
        text_result = await session.execute(text_stmt)
        text_rows = [r for r in text_result.scalars().all() if r.id not in seen_ids]

    combined = (artifact_rows + text_rows)[:_HISTORY_LIMIT]

    return [
        {
            "id": row.id,
            "title": row.title,
            "description": row.description,
            "status": row.status,
            "change_payload": row.change_payload,
            "affected_artifacts": row.affected_artifacts,
        }
        for row in combined
    ]


@router.post("/generate", response_model=ChangeSetCreate)
async def generate_change_set_proposal(
    body: ProposalRequest,
    session: AsyncSession = Depends(get_db),
) -> ChangeSetCreate:
    """Generate a draft Config Change Set from a natural-language prompt.

    Queries the change catalog for approved/applied records matching the prompt
    keywords and injects them as historical context into the LLM request.

    Returns a draft ChangeSetCreate payload ready for user review. This endpoint
    does NOT persist anything; callers should POST to /change-sets to save the draft.
    """
    history = await _fetch_relevant_history(body.prompt, session)
    try:
        return await generate_proposal(body.prompt, history=history or None)
    except AIEngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/from-pr", response_model=ChangeSetRead)
async def generate_change_set_from_pr(
    body: ProposalFromPrRequest,
    client: ADOClient = Depends(get_ado_client),
) -> ChangeSetRead:
    """Generate a draft Config Change Set from an ADO pull request URL.

    Parses the PR URL, fetches the PR title and description from the ADO Git
    REST API, and returns a draft ChangeSetRead with entry_point='pr' and
    status='draft'. This endpoint does NOT persist anything; callers should
    POST to /change-sets to save the draft.
    """
    try:
        _org_name, project, repo, pr_id = parse_ado_pr_url(body.pr_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Validate ADO credentials are configured (org URL + PAT)
    try:
        auth_header = client._client.headers.get("Authorization", "")
    except Exception:
        auth_header = ""
    no_pat_header = f"Basic {base64.b64encode(b':').decode()}"
    if not getattr(client, "org_url", "") or auth_header == no_pat_header:
        raise HTTPException(status_code=422, detail="ADO credentials not configured")

    try:
        pr = await client.get_pull_request(project, repo, pr_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    title = pr.get("title") or f"PR #{pr_id}"
    description = pr.get("description") or f"Auto-generated from PR #{pr_id}"
    source_branch = pr.get("sourceRefName", "")
    target_branch = pr.get("targetRefName", "")
    repo_name = (pr.get("repository") or {}).get("name", repo)

    now = datetime.now(timezone.utc)  # noqa: UP017
    draft = ChangeSetRead(
        id=str(uuid4()),
        title=title,
        description=description,
        entry_point=ChangeSetEntryPoint.pr,
        requested_by="pr-import",
        change_payload={
            "pr_url": body.pr_url,
            "source_branch": source_branch,
            "target_branch": target_branch,
            "repository": repo_name,
        },
        status=ChangeSetStatus.draft,
        created_at=now,
        updated_at=now,
    )

    return draft
