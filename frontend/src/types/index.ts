export type ChangeSetStatus =
  | "draft"
  | "proposed"
  | "approved"
  | "applied"
  | "rejected"
  | "promoted";

export type ApplyStatus = "idle" | "running" | "succeeded" | "failed";

export type ChangeSetEntryPoint = "pr" | "prompt";

export type TargetEnvironment = "sandbox" | "production";

export interface OrgInfo {
  projects: AdoProject[];
  processes: AdoProcess[];
}

export interface AdoProject {
  id: string;
  name: string;
  description?: string;
  state?: string;
}

export interface AdoProcess {
  typeId: string;
  name: string;
  description?: string;
}

export interface ChangeSet {
  id: string;
  title: string;
  description: string | null;
  entry_point: ChangeSetEntryPoint;
  requested_by: string | null;
  change_payload: Record<string, unknown> | null;
  affected_artifacts: string[] | null;
  status: ChangeSetStatus;
  apply_status: ApplyStatus;
  iac_pr_url?: string | null;
  target_environment: TargetEnvironment;
  promoted_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TerraformPlanResult {
  plan_output: string;
  success: boolean;
  has_changes: boolean;
  exit_code: number;
}

export interface TerraformApplyResult {
  success: boolean;
  apply_output: string;
  error: string | null;
}

export interface TerraformImportResult {
  success: boolean;
  import_output: string;
  error: string | null;
}

export interface DriftResource {
  address: string;
  action: string;
}

export interface TerraformDriftResult {
  success: boolean;
  has_drift: boolean;
  resources: DriftResource[];
  error: string | null;
}

export interface ChangeSetCreate {
  title: string;
  description?: string;
  entry_point: ChangeSetEntryPoint;
  requested_by?: string;
  change_payload?: Record<string, unknown>;
  affected_artifacts?: string[];
  target_environment?: TargetEnvironment;
}

export interface SubscriptionCreate {
  subscriber: string;
  artifact_prefix: string;
}

export interface Subscription {
  id: number;
  subscriber: string;
  artifact_prefix: string;
  created_at: string;
}

export interface Notification {
  id: number;
  subscriber: string;
  change_set_id: string;
  change_set_title: string;
  event_type: string;
  old_status: string | null;
  new_status: string | null;
  created_at: string;
}

export interface ApplyLogResponse {
  change_set_id: string;
  apply_status: ApplyStatus;
  stdout: string;
  stderr: string;
  combined_log: string;
}

export interface TerraformOutputResponse {
  change_set_id: string;
  success: boolean;
  output: Record<string, unknown> | null;
  stderr: string;
}

export type TerraformOutputJsonResult = Record<string, unknown> | null;
