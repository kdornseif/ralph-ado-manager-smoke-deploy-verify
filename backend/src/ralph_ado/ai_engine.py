"""AI proposal engine: converts natural-language prompts into Config Change Set drafts."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ralph_ado.config import settings
from ralph_ado.schemas.change_set import ChangeSetCreate, ChangeSetEntryPoint

_OPENAI_CHAT_PATH = "/v1/chat/completions"
_DEFAULT_BASE_URL = "https://api.openai.com"

_SYSTEM_PROMPT = """\
You are an Azure DevOps configuration assistant. Your job is to interpret a natural-language
request and produce a structured Config Change Set proposal.

Respond with ONLY a single valid JSON object - no markdown fences, no prose before or after.
The JSON object must have exactly these keys:
  "title"               - short (5-10 words) summary of the change
  "description"         - 1-3 sentence explanation of what changes and why
  "entry_point"         - always the string "prompt"
  "requested_by"        - person or team extracted from the request, or "unknown"
  "affected_artifacts"  - JSON array of strings listing every ADO entity this change touches,
                          using canonical reference names (e.g. "Custom.StoryPoints",
                          "Microsoft.VSTS.WorkItemTypes.Bug", "Scrum"). Use an empty array []
                          if no specific entity is identifiable.
  "change_payload"      - JSON object describing the ADO configuration change. It MUST include:
                            "action" - one of "create_field" or "create_work_item_type"
                          For "create_field" also include:
                            "process_id"   - ADO process template GUID (empty string if unknown)
                            "wit_ref_name" - work item type reference name
                                             (e.g. "Microsoft.VSTS.WorkItemTypes.Bug")
                            "field"        - object with keys: referenceName, name, type,
                                             required, defaultValue
                          For "create_work_item_type" also include:
                            "process_id" - ADO process template GUID (empty string if unknown)
                            "wit"        - object with keys: name, color (6-char hex, no #),
                                           icon, isDisabled

Do not include any other keys. Do not wrap the JSON in a code block.\
"""


class AIEngineError(Exception):
    """Raised when the LLM call fails or returns an unparseable response."""


def _base_url() -> str:
    return (settings.llm_base_url or _DEFAULT_BASE_URL).rstrip("/")


def _model() -> str:
    return settings.llm_model or "gpt-4o-mini"


def _strip_code_fence(text: str) -> str:
    """Remove optional ```json ... ``` fences that some models still emit."""
    text = text.strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text


async def generate_proposal(
    prompt: str,
    history: list[dict[str, Any]] | None = None,
) -> ChangeSetCreate:
    """Call the configured LLM and return a validated ChangeSetCreate draft.

    Args:
        prompt: The natural-language change request from the user.
        history: Optional list of prior change-set dicts for context injection
                 (used by Task 12 historical context retrieval; currently unused).

    Raises:
        AIEngineError: If LLM credentials are missing, the HTTP call fails,
                       or the response cannot be parsed into a ChangeSetCreate.
    """
    api_key = settings.llm_api_key
    if not api_key:
        raise AIEngineError(
            "LLM_API_KEY is not configured. Set it in your environment or .env file."
        )

    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]

    if history:
        context_block = json.dumps(history, indent=2)
        messages.append(
            {
                "role": "system",
                "content": (
                    "The following past Config Change Sets may be relevant context:\n"
                    f"{context_block}"
                ),
            }
        )

    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": _model(),
        "messages": messages,
        "temperature": 0.2,
    }

    try:
        async with httpx.AsyncClient(
            base_url=_base_url(),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=60.0,
        ) as client:
            response = await client.post(_OPENAI_CHAT_PATH, json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise AIEngineError(
            f"LLM API returned {exc.response.status_code}: {exc.response.text[:300]}"
        ) from exc
    except httpx.RequestError as exc:
        raise AIEngineError(f"LLM API request failed: {exc}") from exc

    try:
        data = response.json()
        raw_content: str = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError) as exc:
        raise AIEngineError(
            f"Unexpected LLM response structure: {response.text[:300]}"
        ) from exc

    cleaned = _strip_code_fence(raw_content)

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIEngineError(
            f"LLM response was not valid JSON: {exc}. Raw content: {cleaned[:300]}"
        ) from exc

    # Ensure entry_point is always "prompt" for AI-generated drafts
    parsed.setdefault("entry_point", ChangeSetEntryPoint.prompt.value)

    try:
        return ChangeSetCreate(**parsed)
    except Exception as exc:
        raise AIEngineError(
            f"LLM response did not match ChangeSetCreate schema: {exc}"
        ) from exc
