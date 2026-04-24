from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, constr


class ChangeSetStatus(StrEnum):
    draft = "draft"
    proposed = "proposed"
    approved = "approved"
    applied = "applied"
    rejected = "rejected"
    promoted = "promoted"


class ApplyStatus(StrEnum):
    idle = "idle"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"


class ChangeSetEntryPoint(StrEnum):
    pr = "pr"
    prompt = "prompt"


class TargetEnvironment(StrEnum):
    sandbox = "sandbox"
    production = "production"


class ApplyResult(BaseModel):
    success: bool
    ado_response: dict | None = None
    error: str | None = None


class ChangeSetBase(BaseModel):
    title: str
    description: str | None = None
    entry_point: ChangeSetEntryPoint
    requested_by: str | None = None
    change_payload: dict | None = None
    affected_artifacts: list[str] | None = None
    iac_pr_url: str | None = None
    target_environment: TargetEnvironment = TargetEnvironment.sandbox


class ChangeSetCreate(ChangeSetBase):
    pass


class ChangeSetRead(ChangeSetBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: ChangeSetStatus
    apply_status: ApplyStatus = ApplyStatus.idle
    promoted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ChangeSetStatusUpdate(BaseModel):
    status: ChangeSetStatus


class AffectedArtifactsUpdate(BaseModel):
    # Each artifact must be a non-empty string; strip surrounding whitespace
    affected_artifacts: list[constr(min_length=1, strip_whitespace=True)]


class TerraformPlanResponse(BaseModel):
    success: bool
    has_changes: bool
    plan_output: str
    error: str | None = None


class TerraformApplyResponse(BaseModel):
    success: bool
    apply_output: str
    error: str | None = None


class TerraformImportResponse(BaseModel):
    success: bool
    import_output: str
    error: str | None = None


class DriftResource(BaseModel):
    address: str
    action: str
    before: dict | None = None
    after: dict | None = None


class TerraformDriftResponse(BaseModel):
    success: bool
    has_drift: bool
    resources: list[DriftResource]
    error: str | None = None


class TerraformOutputResponse(BaseModel):
    change_set_id: str
    success: bool
    output: dict | None = None
    stderr: str


class InterestedPartiesResponse(BaseModel):
    subscribers: list[str]


class ApplyLogResponse(BaseModel):
    change_set_id: str
    apply_status: str
    stdout: str
    stderr: str
    combined_log: str


# ---------------------------------------------------------------------------
# Impacted-party detection schemas
# ---------------------------------------------------------------------------


class ImpactedPartyMatch(BaseModel):
    project: str
    team: str | None = None
    artifact_type: str
    artifact_name: str
    evidence: str


class ImpactedPartiesResponse(BaseModel):
    change_set_id: str
    cached: bool
    scanned_at: str | None = None
    matches: list[ImpactedPartyMatch]
    manual_overrides: list[ImpactedPartyMatch] = []


class ImpactedPartiesPatch(BaseModel):
    overrides: list[ImpactedPartyMatch]
