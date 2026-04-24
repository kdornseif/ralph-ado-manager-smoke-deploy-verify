import type { Subscription, SubscriptionCreate } from "../types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = (data as { detail?: string }).detail ?? res.statusText;
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function createSubscription(
  body: SubscriptionCreate,
): Promise<Subscription> {
  const res = await fetch(`${API_BASE}/subscriptions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handleResponse<Subscription>(res);
}

export async function listSubscriptions(
  subscriber: string,
): Promise<Subscription[]> {
  const qs = new URLSearchParams({ subscriber });
  const res = await fetch(`${API_BASE}/subscriptions?${qs.toString()}`);
  return handleResponse<Subscription[]>(res);
}

export async function deleteSubscription(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/subscriptions/${id}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = (data as { detail?: string }).detail ?? res.statusText;
    throw new Error(detail);
  }
}
