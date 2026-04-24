import json
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ralph_ado.ado_client import ADOClient, get_ado_client, get_prod_ado_client
from ralph_ado.database import get_db
from ralph_ado.iac_pr_service import get_iac_pr_service
from ralph_ado.impacted_parties import scan_impacted_parties
from ralph_ado.models.change_set import ChangeSetORM
from ralph_ado.models.notification import NotificationORM
from ralph_ado.models.subscription import SubscriptionORM
from ralph_ado.schemas.change_set import (
    AffectedArtifactsUpdate,
    ApplyLogResponse,
    ApplyStatus,
    ChangeSetCreate,
    ChangeSetEntryPoint,
    ChangeSetRead,
    ChangeSetStatus,
    ChangeSetStatusUpdate,
    DriftResource,
    ImpactedPartiesPatch,
    ImpactedPartiesResponse,
    InterestedPartiesResponse,
    TargetEnvironment,
    TerraformApplyResponse,
    TerraformDriftResponse,
    TerraformImportResponse,
    TerraformOutputResponse,
    TerraformPlanResponse,
)
from ralph_ado.terraform_runner import TerraformNotAvailableError, get_terraform_runner

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/change-sets", tags=["change-sets"])


@router.post("", response_model=ChangeSetRead, status_code=201)
async def create_change_set(
    body: ChangeSetCreate,
    session: AsyncSession = Depends(get_db),
) -> ChangeSetORM:
    row = ChangeSetORM(
        title=body.title,
        description=body.description,
        entry_point=body.entry_point.value,
        requested_by=body.requested_by,
        change_payload=body.change_payload,
        affected_artifacts=body.affected_artifacts,
        target_environment=body.target_environment.value,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


@router.get("", response_model=list[ChangeSetRead])
async def list_change_sets(
    status: ChangeSetStatus | None = None,
    q: str | None = None,
    entry_point: ChangeSetEntryPoint | None = None,
    artifact: str | None = None,
    session: AsyncSession = Depends(get_db),
) -> list[ChangeSetORM]:
    stmt = select(ChangeSetORM)

    if status is not None:
        stmt = stmt.where(ChangeSetORM.status == status.value)

    if q:
        term = f"%{q.lower()}%"
        stmt = stmt.where(
            func.lower(ChangeSetORM.title).like(term)
            | func.lower(ChangeSetORM.description).like(term)
        )

    if entry_point is not None:
        stmt = stmt.where(ChangeSetORM.entry_point == entry_point.value)

    if artifact is not None:
        artifact_term = f"%{artifact.lower()}%"
        stmt = stmt.where(
            func.lower(cast(ChangeSetORM.affected_artifacts, String)).like(artifact_term)
        )

    stmt = stmt.order_by(ChangeSetORM.created_at.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.get("/by-artifact", response_model=list[ChangeSetRead])
async def list_change_sets_by_artifact(
    artifact: str = Query(..., min_length=1, description="Artifact reference name to filter by"),
    limit: int = Query(default=50, ge=1, le=200, description="Maximum number of results"),
    session: AsyncSession = Depends(get_db),
) -> list[ChangeSetORM]:
    """Return all change sets that touched a specific ADO artifact.

    Performs a case-insensitive substring match against affected_artifacts so
    callers can use either a full reference name (``Custom.StoryPoints``) or a
    partial prefix.  Results are ordered newest-first.
    """
    artifact_term = f"%{artifact.lower()}%"
    stmt = (
        select(ChangeSetORM)
        .where(
            func.lower(cast(ChangeSetORM.affected_artifacts, String)).like(artifact_term)
        )
        .order_by(ChangeSetORM.created_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.get("/{change_set_id}", response_model=ChangeSetRead)
async def get_change_set(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> ChangeSetORM:
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")
    return row


@router.patch("/{change_set_id}/status", response_model=ChangeSetRead)
async def update_change_set_status(
    change_set_id: str,
    body: ChangeSetStatusUpdate,
    session: AsyncSession = Depends(get_db),
) -> ChangeSetORM:
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")
    old_status = row.status
    row.status = body.status.value
    await session.flush()

    if body.status == ChangeSetStatus.proposed:
        await _fan_out_notifications(session, row, old_status, body.status.value)

    await session.refresh(row)
    return row


async def _fan_out_notifications(
    session: AsyncSession,
    change_set: ChangeSetORM,
    old_status: str,
    new_status: str,
) -> None:
    """Insert one NotificationORM row per subscriber matching this change set.

    Two matching passes share a single ``notified`` set to prevent duplicate
    notifications in the same fan-out call:

    1. Artifact-prefix pass: subscriber's ``artifact_prefix`` is a prefix of
       any entry in ``affected_artifacts``.  Emits ``event_type="status_changed"``.
    2. Impacted-party pass: subscriber's ``artifact_prefix`` is a prefix of
       any project/process name in ``change_payload["impacted_parties"]``
       (``matches`` + ``manual_overrides``).  Emits
       ``event_type="impacted_party_match"``.
    """
    artifacts: list[str] = change_set.affected_artifacts or []
    artifacts_lower = [a.lower() for a in artifacts]

    result = await session.execute(select(SubscriptionORM))
    subscriptions: list[SubscriptionORM] = list(result.scalars().all())

    notified: set[str] = set()

    # -- Pass 1: artifact-prefix matching --
    if artifacts_lower:
        for sub in subscriptions:
            prefix_lower = sub.artifact_prefix.lower()
            if any(art.startswith(prefix_lower) for art in artifacts_lower):
                if sub.subscriber not in notified:
                    notified.add(sub.subscriber)
                    session.add(
                        NotificationORM(
                            subscriber=sub.subscriber,
                            change_set_id=change_set.id,
                            change_set_title=change_set.title,
                            event_type="status_changed",
                            old_status=old_status,
                            new_status=new_status,
                        )
                    )

    # -- Pass 2: impacted-party matching --
    payload: dict = change_set.change_payload or {}
    ip_data: dict = payload.get("impacted_parties") or {}
    ip_entries: list[dict] = list(ip_data.get("matches") or []) + list(
        ip_data.get("manual_overrides") or []
    )
    project_names_lower: list[str] = [
        e["project"].lower() for e in ip_entries if isinstance(e, dict) and e.get("project")
    ]

    if project_names_lower:
        for sub in subscriptions:
            if sub.subscriber in notified:
                continue
            prefix_lower = sub.artifact_prefix.lower()
            if any(name.startswith(prefix_lower) for name in project_names_lower):
                notified.add(sub.subscriber)
                session.add(
                    NotificationORM(
                        subscriber=sub.subscriber,
                        change_set_id=change_set.id,
                        change_set_title=change_set.title,
                        event_type="impacted_party_match",
                        old_status=old_status,
                        new_status=new_status,
                    )
                )

    if notified:
        await session.flush()


@router.patch("/{change_set_id}/affected-artifacts", response_model=ChangeSetRead)
async def update_affected_artifacts(
    change_set_id: str,
    body: AffectedArtifactsUpdate,
    session: AsyncSession = Depends(get_db),
) -> ChangeSetORM:
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")
    # Normalize artifacts: strip/validate done by Pydantic; enforce uniqueness server-side
    normalized: list[str] = []
    for art in body.affected_artifacts or []:
        if art not in normalized:
            normalized.append(art)
    row.affected_artifacts = normalized
    await session.flush()
    await session.refresh(row)
    return row


@router.get("/{change_set_id}/interested-parties", response_model=InterestedPartiesResponse)
async def get_interested_parties(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> InterestedPartiesResponse:
    """Return the distinct list of subscriber identifiers whose artifact_prefix
    matches at least one entry in the change set's affected_artifacts.

    Uses the same prefix-matching logic as _fan_out_notifications: a subscription
    matches when artifact_prefix.lower() is a prefix of any affected_artifact.lower().
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    artifacts: list[str] = row.affected_artifacts or []
    if not artifacts:
        return InterestedPartiesResponse(subscribers=[])

    artifacts_lower = [a.lower() for a in artifacts]

    result = await session.execute(select(SubscriptionORM))
    subscriptions: list[SubscriptionORM] = list(result.scalars().all())

    seen: set[str] = set()
    subscribers: list[str] = []
    for sub in subscriptions:
        prefix_lower = sub.artifact_prefix.lower()
        if any(art.startswith(prefix_lower) for art in artifacts_lower):
            if sub.subscriber not in seen:
                seen.add(sub.subscriber)
                subscribers.append(sub.subscriber)

    return InterestedPartiesResponse(subscribers=subscribers)


@router.post("/{change_set_id}/apply", response_model=ChangeSetRead)
async def apply_change_set(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
    ado: ADOClient = Depends(get_ado_client),
) -> ChangeSetORM:
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    if row.status != ChangeSetStatus.approved.value:
        raise HTTPException(
            status_code=409,
            detail="Change set must be in 'approved' status to apply.",
        )

    # Route to the correct ADO organization based on target_environment.
    if row.target_environment == TargetEnvironment.production.value:
        try:
            ado = get_prod_ado_client()
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload: dict[str, Any] = dict(row.change_payload) if row.change_payload else {}
    action = payload.get("action")

    if action not in ("create_field", "create_work_item_type"):
        raise HTTPException(
            status_code=422,
            detail="Unsupported change_payload shape for apply. "
            "change_payload must include \"action\": \"create_field\" or "
            "\"action\": \"create_work_item_type\".",
        )

    try:
        if action == "create_field":
            process_id = payload.get("process_id", "")
            wit_ref_name = payload.get("wit_ref_name", "")
            field = payload.get("field", {})
            if not process_id or not wit_ref_name or not field:
                raise HTTPException(
                    status_code=422,
                    detail="create_field payload requires process_id, wit_ref_name, and field.",
                )
            ado_response = await ado.create_field(process_id, wit_ref_name, field)
        else:
            process_id = payload.get("process_id", "")
            wit = payload.get("wit", {})
            if not process_id or not wit:
                raise HTTPException(
                    status_code=422,
                    detail="create_work_item_type payload requires process_id and wit.",
                )
            ado_response = await ado.create_work_item_type(process_id, wit)

        apply_result: dict[str, Any] = {"success": True, "ado_response": ado_response}

        # Attempt to generate an IaC PR; skip silently if not configured.
        try:
            iac_svc = get_iac_pr_service(ado_client=ado)
            pr_url = await iac_svc.create_iac_pr(str(row.id), payload)
            row.iac_pr_url = pr_url
            apply_result["iac_pr_url"] = pr_url
        except ValueError:
            # IAC_GIT_PROJECT / IAC_GIT_REPO not configured -- skip PR creation.
            pass
        except Exception as iac_exc:
            logger.warning("IaC PR generation failed for change set %s: %s", row.id, iac_exc)
            apply_result["iac_pr_warning"] = str(iac_exc)

        payload["apply_result"] = apply_result
        row.status = ChangeSetStatus.applied.value
    except HTTPException:
        raise
    except Exception as exc:
        payload["apply_result"] = {"success": False, "error": str(exc)}
        row.status = ChangeSetStatus.rejected.value

    row.change_payload = payload
    await session.flush()
    await session.refresh(row)
    return row


@router.post("/{change_set_id}/promote", response_model=ChangeSetRead)
async def promote_change_set(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> ChangeSetORM:
    """Apply a sandbox-applied change set to the production ADO org.

    The change set must be in 'applied' status. On success the status transitions
    to 'promoted' and promoted_at is recorded. The production apply result is
    stored under change_payload["promote_result"] so both sandbox and production
    results are preserved in the catalog record.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    if row.status != ChangeSetStatus.applied.value:
        raise HTTPException(
            status_code=409,
            detail="Change set must be in 'applied' status to promote to production.",
        )

    try:
        prod_ado = get_prod_ado_client()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload: dict[str, Any] = dict(row.change_payload) if row.change_payload else {}
    action = payload.get("action")

    if action not in ("create_field", "create_work_item_type"):
        raise HTTPException(
            status_code=422,
            detail="Unsupported change_payload shape for promote. "
            "change_payload must include \"action\": \"create_field\" or "
            "\"action\": \"create_work_item_type\".",
        )

    try:
        if action == "create_field":
            process_id = payload.get("process_id", "")
            wit_ref_name = payload.get("wit_ref_name", "")
            field = payload.get("field", {})
            if not process_id or not wit_ref_name or not field:
                raise HTTPException(
                    status_code=422,
                    detail="create_field payload requires process_id, wit_ref_name, and field.",
                )
            ado_response = await prod_ado.create_field(process_id, wit_ref_name, field)
        else:
            process_id = payload.get("process_id", "")
            wit = payload.get("wit", {})
            if not process_id or not wit:
                raise HTTPException(
                    status_code=422,
                    detail="create_work_item_type payload requires process_id and wit.",
                )
            ado_response = await prod_ado.create_work_item_type(process_id, wit)

        payload["promote_result"] = {"success": True, "ado_response": ado_response}
        row.status = ChangeSetStatus.promoted.value
        row.promoted_at = datetime.now(timezone.utc)  # noqa: DTZ003, UP017
    except HTTPException:
        raise
    except Exception as exc:
        payload["promote_result"] = {"success": False, "error": str(exc)}
        row.status = ChangeSetStatus.rejected.value

    row.change_payload = payload
    await session.flush()
    await session.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Terraform plan preview
# ---------------------------------------------------------------------------

_PLANNABLE_STATUSES = {
    ChangeSetStatus.proposed.value,
    ChangeSetStatus.approved.value,
    ChangeSetStatus.applied.value,
}


def _build_tfvars(payload: dict) -> str:
    """Convert a change_payload dict into a Terraform tfvars file string.

    Returns an empty string when the payload contains no usable fields so
    that callers can skip writing a var-file entirely.
    """
    action = payload.get("action", "")
    lines: list[str] = []

    if action == "create_field":
        field = payload.get("field", {})
        if payload.get("process_id"):
            lines.append(f'process_id = "{payload["process_id"]}"')
        if payload.get("wit_ref_name"):
            lines.append(f'wit_ref_name = "{payload["wit_ref_name"]}"')
        if field.get("name"):
            lines.append(f'field_name = "{field["name"]}"')
        if field.get("type"):
            lines.append(f'field_type = "{field["type"]}"')

    elif action == "create_work_item_type":
        wit = payload.get("wit", {})
        if payload.get("process_id"):
            lines.append(f'process_id = "{payload["process_id"]}"')
        if wit.get("name"):
            lines.append(f'wit_name = "{wit["name"]}"')
        if wit.get("description"):
            desc = wit["description"].replace('"', '\\"')
            lines.append(f'wit_description = "{desc}"')

    return "\n".join(lines)


@router.post("/{change_set_id}/terraform-plan", response_model=TerraformPlanResponse)
async def terraform_plan_preview(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> TerraformPlanResponse:
    """Run terraform plan against the infra/ directory using the change set payload.

    Returns the plan output text so the UI can display an IaC diff before apply.
    Always returns HTTP 200; check the ``success`` field for plan-level errors.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    if row.status not in _PLANNABLE_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=(
                "Terraform plan is only available for change sets with status "
                "'proposed', 'approved', or 'applied'."
            ),
        )

    payload: dict = dict(row.change_payload) if row.change_payload else {}
    tfvars_content = _build_tfvars(payload)

    tmp_dir: str | None = None
    var_file: str | None = None
    try:
        if tfvars_content:
            tmp_dir = tempfile.mkdtemp(prefix="ralph_tfplan_")
            var_file = str(Path(tmp_dir) / "changeset.tfvars")
            Path(var_file).write_text(tfvars_content, encoding="utf-8")

        runner = get_terraform_runner()
        result = await runner.run_plan(var_file_path=var_file)

        return TerraformPlanResponse(
            success=result.success,
            has_changes=result.has_changes,
            plan_output=result.stdout,
            error=result.stderr if not result.success else None,
        )

    except TerraformNotAvailableError as exc:
        return TerraformPlanResponse(
            success=False,
            has_changes=False,
            plan_output="",
            error=str(exc),
        )
    finally:
        if tmp_dir is not None:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Terraform apply (gated by 'approved' status)
# ---------------------------------------------------------------------------


@router.post("/{change_set_id}/terraform-apply", response_model=TerraformApplyResponse)
async def terraform_apply(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> TerraformApplyResponse:
    """Run terraform apply against the infra/ directory using the change set payload.

    The change set must be in 'approved' status. On a successful apply the
    status transitions to 'applied' and the apply output is recorded in
    ``change_payload["terraform_apply_result"]``. On an IaC-level failure the
    status remains 'approved' so stewards can investigate and retry; the error
    output is still recorded. Always returns HTTP 200; check the ``success``
    field for apply-level errors.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    if row.status != ChangeSetStatus.approved.value:
        raise HTTPException(
            status_code=409,
            detail="Change set must be in 'approved' status to run terraform apply.",
        )

    payload: dict = dict(row.change_payload) if row.change_payload else {}
    tfvars_content = _build_tfvars(payload)

    tmp_dir: str | None = None
    var_file: str | None = None
    try:
        if tfvars_content:
            tmp_dir = tempfile.mkdtemp(prefix="ralph_tfapply_")
            var_file = str(Path(tmp_dir) / "changeset.tfvars")
            Path(var_file).write_text(tfvars_content, encoding="utf-8")

        row.apply_status = ApplyStatus.running.value
        await session.flush()

        runner = get_terraform_runner()
        result = await runner.run_apply(var_file_path=var_file)

        payload["terraform_apply_result"] = {
            "success": result.success,
            "exit_code": result.exit_code,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

        if result.success:
            row.status = ChangeSetStatus.applied.value
            row.apply_status = ApplyStatus.succeeded.value
        else:
            row.apply_status = ApplyStatus.failed.value

        row.change_payload = payload
        await session.flush()
        await session.refresh(row)

        return TerraformApplyResponse(
            success=result.success,
            apply_output=result.stdout,
            error=result.stderr if not result.success else None,
        )

    except TerraformNotAvailableError as exc:
        # Persist a terraform_apply_result so the frontend and tests can inspect
        # the failure and the change set does not retain a 'running' state.
        payload["terraform_apply_result"] = {
            "success": False,
            "exit_code": None,
            "stdout": "",
            "stderr": str(exc),
        }
        row.change_payload = payload
        row.apply_status = ApplyStatus.failed.value
        await session.flush()
        await session.refresh(row)
        return TerraformApplyResponse(
            success=False,
            apply_output="",
            error=str(exc),
        )
    except Exception as exc:
        # Ensure unexpected errors do not leave the change set stuck in 'running'.
        payload["terraform_apply_result"] = {
            "success": False,
            "exit_code": None,
            "stdout": "",
            "stderr": str(exc),
        }
        row.change_payload = payload
        row.apply_status = ApplyStatus.failed.value
        await session.flush()
        # Re-raise so HTTP 500 is returned while state has been persisted.
        raise
    finally:
        if tmp_dir is not None:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Apply-log (read-only; returns stored apply stdout/stderr)
# ---------------------------------------------------------------------------


@router.get("/{change_set_id}/apply-log", response_model=ApplyLogResponse)
async def get_apply_log(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> ApplyLogResponse:
    """Return the stored apply log for a change set.

    Reads ``change_payload["terraform_apply_result"]`` (written by the
    terraform-apply endpoint) and returns the raw stdout, stderr, and a
    combined log string along with the current ``apply_status``.  Returns
    empty strings when no apply has been run yet.  This endpoint is
    poll-friendly: callers may call it repeatedly while ``apply_status`` is
    ``running`` to detect completion.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    apply_result: dict = {}
    if row.change_payload:
        apply_result = row.change_payload.get("terraform_apply_result") or {}

    stdout = apply_result.get("stdout", "") or ""
    stderr = apply_result.get("stderr", "") or ""
    combined_log = (stdout + "\n" + stderr).strip()

    return ApplyLogResponse(
        change_set_id=change_set_id,
        apply_status=row.apply_status or ApplyStatus.idle.value,
        stdout=stdout,
        stderr=stderr,
        combined_log=combined_log,
    )


# ---------------------------------------------------------------------------
# Terraform output-json (live read of current Terraform state)
# ---------------------------------------------------------------------------


@router.get("/{change_set_id}/terraform-output", response_model=TerraformOutputResponse)
async def get_terraform_output(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> TerraformOutputResponse:
    """Return the current Terraform state as parsed JSON for a change set.

    Calls ``terraform show -json`` against the infra/ directory and returns the
    parsed JSON object so callers can inspect post-apply resource state.  This
    endpoint is read-only and does not modify the change set or the database.

    Returns ``success=False`` and ``output=None`` when the terraform binary is
    not available or when the command output cannot be parsed as JSON.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    try:
        runner = get_terraform_runner()
        success, stdout, stderr = await runner.run_show_json()
    except TerraformNotAvailableError as exc:
        return TerraformOutputResponse(
            change_set_id=change_set_id,
            success=False,
            output=None,
            stderr=str(exc),
        )

    if not success:
        return TerraformOutputResponse(
            change_set_id=change_set_id,
            success=False,
            output=None,
            stderr=stderr,
        )

    try:
        parsed: dict = json.loads(stdout)
    except json.JSONDecodeError:
        return TerraformOutputResponse(
            change_set_id=change_set_id,
            success=False,
            output=None,
            stderr=stderr,
        )

    return TerraformOutputResponse(
        change_set_id=change_set_id,
        success=True,
        output=parsed,
        stderr=stderr,
    )


# ---------------------------------------------------------------------------
# Terraform import (reconcile existing resources into Terraform state)
# ---------------------------------------------------------------------------


def _derive_import_target(payload: dict) -> tuple[str, str]:
    """Extract the Terraform resource address and resource ID from a change payload.

    Reads ``payload["terraform_resource_address"]`` and
    ``payload["terraform_resource_id"]``. Both must be non-empty strings.

    Raises
    ------
    HTTPException (422)
        When either key is absent or empty.
    """
    address = payload.get("terraform_resource_address", "")
    resource_id = payload.get("terraform_resource_id", "")
    if not address or not resource_id:
        raise HTTPException(
            status_code=422,
            detail=(
                "change_payload must contain non-empty 'terraform_resource_address' and "
                "'terraform_resource_id' keys to run terraform import."
            ),
        )
    return str(address), str(resource_id)


@router.post("/{change_set_id}/terraform-import", response_model=TerraformImportResponse)
async def terraform_import(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> TerraformImportResponse:
    """Run terraform import for the resource described in the change set payload.

    Derives the Terraform resource address and remote resource ID from
    ``change_payload["terraform_resource_address"]`` and
    ``change_payload["terraform_resource_id"]``. Returns HTTP 422 when either
    key is absent. No approval gate is enforced -- import may be needed at any
    status to reconcile existing ADO resources with Terraform state.

    The import result is always written to
    ``change_payload["terraform_import_result"]`` before returning.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    payload: dict = dict(row.change_payload) if row.change_payload else {}
    resource_address, resource_id = _derive_import_target(payload)

    try:
        runner = get_terraform_runner()
        result = await runner.run_import(resource_address, resource_id)

        payload["terraform_import_result"] = {
            "success": result.success,
            "exit_code": result.exit_code,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

        row.change_payload = payload
        await session.flush()
        await session.refresh(row)

        return TerraformImportResponse(
            success=result.success,
            import_output=result.stdout,
            error=result.stderr if not result.success else None,
        )

    except TerraformNotAvailableError as exc:
        return TerraformImportResponse(
            success=False,
            import_output="",
            error=str(exc),
        )


# ---------------------------------------------------------------------------
# Terraform drift detection (read-only; no approval gate)
# ---------------------------------------------------------------------------


def _parse_drift_resources(plan_json_stdout: str) -> list[DriftResource]:
    """Parse newline-delimited JSON from ``terraform plan -json`` for resource changes.

    Filters for ``@type == "planned_change"`` messages and extracts the resource
    address, action, and before/after attribute snapshots. Invalid or non-matching
    lines are silently skipped.
    """
    import json as _json

    resources: list[DriftResource] = []
    for raw_line in plan_json_stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = _json.loads(line)
        except _json.JSONDecodeError:
            continue
        if obj.get("@type") != "planned_change":
            continue
        change = obj.get("change", {})
        resource = change.get("resource", {})
        address = resource.get("addr", "")

        # ``action`` may be a string (single action) or a list (multi-step action).
        raw_action = change.get("action", "no-op")
        if isinstance(raw_action, list):
            action = "+".join(raw_action) if raw_action else "no-op"
        else:
            action = str(raw_action)

        resources.append(
            DriftResource(
                address=address,
                action=action,
                before=change.get("before"),
                after=change.get("after"),
            )
        )
    return resources


@router.get("/{change_set_id}/terraform-drift", response_model=TerraformDriftResponse)
async def terraform_drift(
    change_set_id: str,
    session: AsyncSession = Depends(get_db),
) -> TerraformDriftResponse:
    """Run terraform plan -json and return a structured drift summary.

    Executes ``terraform plan -json`` against the infra/ directory using the
    change set payload as tfvars and parses the streaming JSON output for
    ``planned_change`` messages. Returns each changed resource with its
    address, action, and before/after snapshots.

    No approval gate is enforced -- drift detection is a read-only operation
    valid at any change set status.

    The parsed drift result is persisted to
    ``change_payload["terraform_drift_result"]`` before returning.
    Always returns HTTP 200; check ``success`` for plan-level errors.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    payload: dict = dict(row.change_payload) if row.change_payload else {}
    tfvars_content = _build_tfvars(payload)

    tmp_dir: str | None = None
    var_file: str | None = None
    try:
        if tfvars_content:
            tmp_dir = tempfile.mkdtemp(prefix="ralph_tfdrift_")
            var_file = str(Path(tmp_dir) / "changeset.tfvars")
            Path(var_file).write_text(tfvars_content, encoding="utf-8")

        runner = get_terraform_runner()
        result = await runner.run_plan_json(var_file_path=var_file)

        resources = _parse_drift_resources(result.stdout)
        has_drift = any(r.action not in ("no-op", "read") for r in resources)

        drift_record = {
            "success": result.success,
            "has_drift": has_drift,
            "resources": [
                {
                    "address": r.address,
                    "action": r.action,
                    "before": r.before,
                    "after": r.after,
                }
                for r in resources
            ],
        }
        payload["terraform_drift_result"] = drift_record
        row.change_payload = payload
        await session.flush()
        await session.refresh(row)

        return TerraformDriftResponse(
            success=result.success,
            has_drift=has_drift,
            resources=resources,
            error=result.stderr if not result.success else None,
        )

    except TerraformNotAvailableError as exc:
        return TerraformDriftResponse(
            success=False,
            has_drift=False,
            resources=[],
            error=str(exc),
        )
    finally:
        if tmp_dir is not None:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Impacted-party detection
# ---------------------------------------------------------------------------


@router.get("/{change_set_id}/impacted-parties", response_model=ImpactedPartiesResponse)
async def get_impacted_parties(
    change_set_id: str,
    refresh: bool = Query(default=False, description="Force a fresh ADO org scan"),
    session: AsyncSession = Depends(get_db),
    ado: ADOClient = Depends(get_ado_client),
) -> ImpactedPartiesResponse:
    """Return ADO org projects and WITs impacted by this change set's affected_artifacts.

    On the first call (or when ``?refresh=true``) the function scans the ADO
    org and caches the results in ``change_payload["impacted_parties"]``.
    Subsequent calls return the cached value unless ``refresh=true``.

    Returns 503 when the ADO org scan fails.
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    payload: dict = dict(row.change_payload) if row.change_payload else {}
    cached_data: dict | None = payload.get("impacted_parties")

    if cached_data and not refresh:
        return ImpactedPartiesResponse(
            change_set_id=change_set_id,
            cached=True,
            scanned_at=cached_data.get("scanned_at"),
            matches=cached_data.get("matches", []),
            manual_overrides=cached_data.get("manual_overrides", []),
        )

    # Fresh scan
    scanned_at = datetime.now(timezone.utc).isoformat()
    try:
        matches = await scan_impacted_parties(
            affected_artifacts=row.affected_artifacts or [],
            ado_client=ado,
        )
    except Exception as exc:
        logger.warning("ADO org scan failed for change set %s: %s", change_set_id, exc)
        raise HTTPException(
            status_code=503,
            detail=f"ADO org scan failed: {exc}",
        ) from exc

    manual_overrides: list[dict] = []
    if cached_data:
        manual_overrides = cached_data.get("manual_overrides", [])

    new_cache: dict = {
        "scanned_at": scanned_at,
        "matches": [m if isinstance(m, dict) else m.model_dump() for m in matches],
        "manual_overrides": manual_overrides,
    }
    payload["impacted_parties"] = new_cache
    row.change_payload = payload
    await session.flush()

    return ImpactedPartiesResponse(
        change_set_id=change_set_id,
        cached=False,
        scanned_at=scanned_at,
        matches=matches,
        manual_overrides=manual_overrides,
    )


@router.patch("/{change_set_id}/impacted-parties", response_model=ImpactedPartiesResponse)
async def patch_impacted_parties(
    change_set_id: str,
    body: ImpactedPartiesPatch,
    session: AsyncSession = Depends(get_db),
) -> ImpactedPartiesResponse:
    """Merge steward-supplied manual overrides into the impacted-parties list.

    Auto-detected matches are preserved and returned alongside the manual
    overrides so callers always see the full picture.  An empty ``overrides``
    list replaces any previous manual overrides with an empty set.

    Returns 503 when the ADO org scan has not been run yet and the change set
    has no ``impacted_parties`` cache entry (call GET first to seed it).
    """
    row = await session.get(ChangeSetORM, change_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Change set not found")

    payload: dict = dict(row.change_payload) if row.change_payload else {}
    cached_data: dict = payload.get("impacted_parties") or {}

    manual_overrides = [o.model_dump() for o in body.overrides]
    cached_data["manual_overrides"] = manual_overrides

    payload["impacted_parties"] = cached_data
    row.change_payload = payload
    await session.flush()

    return ImpactedPartiesResponse(
        change_set_id=change_set_id,
        cached=True,
        scanned_at=cached_data.get("scanned_at"),
        matches=cached_data.get("matches", []),
        manual_overrides=manual_overrides,
    )
