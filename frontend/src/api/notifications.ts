import type { Notification } from "../types";
import { API_BASE } from "./config";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = (data as { detail?: string }).detail ?? res.statusText;
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function listNotifications(
  subscriber: string,
  limit?: number,
): Promise<Notification[]> {
  const qs = new URLSearchParams({ subscriber });
  if (limit !== undefined) qs.set("limit", String(limit));
  const res = await fetch(`${API_BASE}/notifications?${qs.toString()}`);
  return handleResponse<Notification[]>(res);
}
