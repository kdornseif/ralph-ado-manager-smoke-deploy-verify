import type { OrgInfo } from "../types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

export async function testAdoConnection(
  orgUrl: string,
  pat: string
): Promise<OrgInfo> {
  const response = await fetch(`${API_BASE}/ado/test-connection`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ org_url: orgUrl, pat }),
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = (data as { detail?: string }).detail ?? response.statusText;
    throw new Error(detail);
  }

  return response.json() as Promise<OrgInfo>;
}
