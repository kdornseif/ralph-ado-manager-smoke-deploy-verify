import type { ApplyLogResponse, ChangeSet, ChangeSetCreate, TerraformApplyResult, TerraformDriftResult, TerraformImportResult, TerraformOutputResponse, TerraformPlanResult } from "../types";
import { API_BASE } from "./config";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = (data as { detail?: string }).detail ?? res.statusText;
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function generateProposal(prompt: string): Promise<ChangeSetCreate> {
  const res = await fetch(`${API_BASE}/proposals/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt }),
  });
  return handleResponse<ChangeSetCreate>(res);
}

export async function generateProposalFromPr(prUrl: string): Promise<ChangeSetCreate> {
  const res = await fetch(`${API_BASE}/proposals/from-pr`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pr_url: prUrl }),
  });
  return handleResponse<ChangeSetCreate>(res);
}

export async function createChangeSet(body: ChangeSetCreate): Promise<ChangeSet> {
  const res = await fetch(`${API_BASE}/change-sets`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handleResponse<ChangeSet>(res);
}

export async function listChangeSets(params?: {
  status?: string;
  q?: string;
  entry_point?: string;
  artifact?: string;
}): Promise<ChangeSet[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.q) qs.set("q", params.q);
  if (params?.entry_point) qs.set("entry_point", params.entry_point);
  if (params?.artifact) qs.set("artifact", params.artifact);
  const queryString = qs.toString();
  const url = queryString
    ? `${API_BASE}/change-sets?${queryString}`
    : `${API_BASE}/change-sets`;
  const res = await fetch(url);
  return handleResponse<ChangeSet[]>(res);
}

export async function getChangeSet(id: string): Promise<ChangeSet> {
  const res = await fetch(`${API_BASE}/change-sets/${id}`);
  return handleResponse<ChangeSet>(res);
}

export async function updateChangeSetStatus(
  id: string,
  status: string,
): Promise<ChangeSet> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  return handleResponse<ChangeSet>(res);
}

export async function applyChangeSet(id: string): Promise<ChangeSet> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/apply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return handleResponse<ChangeSet>(res);
}

export async function getTerraformPlan(id: string): Promise<TerraformPlanResult> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/terraform-plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return handleResponse<TerraformPlanResult>(res);
}

export async function promoteChangeSet(id: string): Promise<ChangeSet> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/promote`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return handleResponse<ChangeSet>(res);
}

export async function patchAffectedArtifacts(
  id: string,
  artifacts: string[],
): Promise<ChangeSet> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/affected-artifacts`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ affected_artifacts: artifacts }),
  });
  return handleResponse<ChangeSet>(res);
}

export async function getInterestedParties(id: string): Promise<{ subscribers: string[] }> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/interested-parties`);
  return handleResponse<{ subscribers: string[] }>(res);
}

export async function runTerraformApply(id: string): Promise<TerraformApplyResult> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/terraform-apply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return handleResponse<TerraformApplyResult>(res);
}

export async function runTerraformDrift(id: string): Promise<TerraformDriftResult> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/terraform-drift`);
  return handleResponse<TerraformDriftResult>(res);
}

export async function runTerraformImport(id: string): Promise<TerraformImportResult> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/terraform-import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return handleResponse<TerraformImportResult>(res);
}

export async function getApplyLog(id: string): Promise<ApplyLogResponse> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/apply-log`);
  return handleResponse<ApplyLogResponse>(res);
}

export async function getTerraformOutput(id: string): Promise<TerraformOutputResponse> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/terraform-output`);
  return handleResponse<TerraformOutputResponse>(res);
}

export async function getTerraformOutputJson(id: string): Promise<Record<string, unknown> | null> {
  const res = await fetch(`${API_BASE}/change-sets/${id}/terraform-output`);
  const data = await handleResponse<TerraformOutputResponse>(res);
  return data.output ?? null;
}
