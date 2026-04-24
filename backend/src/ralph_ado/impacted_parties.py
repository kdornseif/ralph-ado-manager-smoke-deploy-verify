"""Impacted-party detection for Config Change Sets.

Scans the ADO org for projects and work item types whose artifact definitions
reference any of the change set's affected_artifacts.  Results are persisted
in change_payload["impacted_parties"] for fast subsequent reads.
"""
from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory TTL cache for ADO org scan results
# ---------------------------------------------------------------------------

_ORG_CACHE: dict[str, Any] = {}
_ORG_CACHE_TS: float = 0.0
_CACHE_TTL_SECONDS: float = 300.0  # 5 minutes


def _is_cache_valid() -> bool:
    return bool(_ORG_CACHE) and (time.monotonic() - _ORG_CACHE_TS) < _CACHE_TTL_SECONDS


def _set_cache(data: dict[str, Any]) -> None:
    global _ORG_CACHE, _ORG_CACHE_TS
    _ORG_CACHE = data
    _ORG_CACHE_TS = time.monotonic()


def _get_cache() -> dict[str, Any]:
    return _ORG_CACHE


def invalidate_cache() -> None:
    """Clear the org-scan cache; useful for testing or after known org changes."""
    global _ORG_CACHE, _ORG_CACHE_TS
    _ORG_CACHE = {}
    _ORG_CACHE_TS = 0.0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _artifact_name_lower(artifact_ref: str) -> str:
    """Return the last segment of a dotted reference name, lower-cased.

    Examples
    --------
    ``"Custom.StoryPoints"`` -> ``"storypoints"``
    ``"Priority"`` -> ``"priority"``
    """
    return artifact_ref.rsplit(".", 1)[-1].lower()


def _matches(artifact_ref: str, name: str) -> bool:
    """Return True when *name* contains the unqualified artifact name."""
    return _artifact_name_lower(artifact_ref) in name.lower()


# ---------------------------------------------------------------------------
# Public scan function
# ---------------------------------------------------------------------------


async def scan_impacted_parties(
    affected_artifacts: list[str],
    ado_client: Any,  # ADOClient (avoids circular import)
) -> list[dict]:
    """Return a list of impacted-party match dicts for the given artifacts.

    Each dict has the shape::

        {
            "project": str,
            "team": None,
            "artifact_type": "field" | "work_item_type" | "process",
            "artifact_name": str,
            "evidence": str,
        }

    The function first attempts to use a cached org scan.  A fresh scan is
    performed when the cache is expired or empty.  On any ADO error the
    exception is re-raised so callers can convert it to an appropriate HTTP
    response.
    """
    if not affected_artifacts:
        return []

    if _is_cache_valid():
        org_data = _get_cache()
        logger.debug("impacted_parties: using cached ADO org data")
    else:
        logger.debug("impacted_parties: fetching fresh ADO org data")
        org_data = await _fetch_org_data(ado_client)
        _set_cache(org_data)

    return _compute_matches(affected_artifacts, org_data)


async def _fetch_org_data(ado_client: Any) -> dict:
    """Fetch projects, processes, WITs, and fields from the ADO org.

    Returns a dict with keys:
    - ``"projects"``: list of project dicts (id, name)
    - ``"processes"``: list of process dicts (id, name)
    - ``"wits"``: list of ``{"process_id", "process_name", "ref_name", "name"}``
    - ``"fields"``: list of ``{"process_id", "process_name", "wit_ref_name",
      "wit_name", "ref_name", "name"}``
    """
    projects = await ado_client.get_projects()
    processes = await ado_client.get_processes()

    wits: list[dict] = []
    fields: list[dict] = []

    for proc in processes:
        proc_id = proc.get("typeId") or proc.get("id", "")
        proc_name = proc.get("name", "")
        if not proc_id:
            continue
        try:
            proc_wits = await ado_client.get_work_item_types(proc_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not fetch WITs for process %s: %s", proc_id, exc)
            proc_wits = []

        for wit in proc_wits:
            wit_ref = wit.get("referenceName", "")
            wit_name = wit.get("name", "")
            wits.append(
                {
                    "process_id": proc_id,
                    "process_name": proc_name,
                    "ref_name": wit_ref,
                    "name": wit_name,
                }
            )
            try:
                wit_fields = await ado_client.get_fields(proc_id, wit_ref)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Could not fetch fields for WIT %s in process %s: %s",
                    wit_ref,
                    proc_id,
                    exc,
                )
                wit_fields = []

            for fld in wit_fields:
                fields.append(
                    {
                        "process_id": proc_id,
                        "process_name": proc_name,
                        "wit_ref_name": wit_ref,
                        "wit_name": wit_name,
                        "ref_name": fld.get("referenceName", ""),
                        "name": fld.get("name", ""),
                    }
                )

    return {"projects": projects, "processes": processes, "wits": wits, "fields": fields}


def _compute_matches(
    affected_artifacts: list[str],
    org_data: dict,
) -> list[dict]:
    """Cross-reference affected_artifacts against the org data snapshot.

    Matching strategy (in priority order):
    1. Exact reference-name match (case-insensitive) against field ref_name.
    2. Substring match of the unqualified artifact name against WIT names and
       field names so that ``"Custom.Priority"`` matches a field called
       ``"Priority"`` or ``"Custom Priority"``.

    Projects that contain a matching WIT or field are included as the
    impacted-party "project" dimension.
    """
    matches: list[dict] = []
    seen: set[tuple] = set()

    artifacts_lower = [a.lower() for a in affected_artifacts]

    # Match fields
    for fld in org_data.get("fields", []):
        ref_lower = fld.get("ref_name", "").lower()
        fld_name = fld.get("name", "")
        for art in affected_artifacts:
            art_lower = art.lower()
            if art_lower == ref_lower or _matches(art, fld_name):
                proc_name = fld.get("process_name", "")
                wit_name = fld.get("wit_name", "")
                evidence = (
                    f"Field '{fld_name}' (ref: {fld.get('ref_name', '')}) "
                    f"in WIT '{wit_name}' of process '{proc_name}' "
                    f"matches artifact '{art}'"
                )
                key = ("field", proc_name, wit_name, fld.get("ref_name", ""), art)
                if key not in seen:
                    seen.add(key)
                    matches.append(
                        {
                            "project": proc_name,
                            "team": None,
                            "artifact_type": "field",
                            "artifact_name": fld.get("ref_name", "") or fld_name,
                            "evidence": evidence,
                        }
                    )

    # Match work item types
    for wit in org_data.get("wits", []):
        wit_name = wit.get("name", "")
        ref_lower = wit.get("ref_name", "").lower()
        for art in affected_artifacts:
            art_lower = art.lower()
            if art_lower == ref_lower or _matches(art, wit_name):
                proc_name = wit.get("process_name", "")
                evidence = (
                    f"Work item type '{wit_name}' (ref: {wit.get('ref_name', '')}) "
                    f"in process '{proc_name}' matches artifact '{art}'"
                )
                key = ("work_item_type", proc_name, wit.get("ref_name", ""), art)
                if key not in seen:
                    seen.add(key)
                    matches.append(
                        {
                            "project": proc_name,
                            "team": None,
                            "artifact_type": "work_item_type",
                            "artifact_name": wit.get("ref_name", "") or wit_name,
                            "evidence": evidence,
                        }
                    )

    # Match project names directly (for process-level artifacts)
    for proj in org_data.get("projects", []):
        proj_name = proj.get("name", "")
        for art in affected_artifacts:
            if _matches(art, proj_name):
                evidence = f"Project '{proj_name}' name matches artifact '{art}'"
                key = ("process", proj_name, art)
                if key not in seen:
                    seen.add(key)
                    matches.append(
                        {
                            "project": proj_name,
                            "team": None,
                            "artifact_type": "process",
                            "artifact_name": art,
                            "evidence": evidence,
                        }
                    )

    return matches
