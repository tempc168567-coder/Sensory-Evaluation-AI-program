const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";

export interface PortalSession {
  id: string;
  deployment_name: string;
  study_title: string;
  started_at: string;
  completed_at: string | null;
  status: string;
}

export interface PortalSlot {
  id: string;
  deployment_name: string;
  booth_label: string;
  slot_time: string;
  status: string;
}

export interface PortalData {
  panelist_id: string;
  display_name: string | null;
  email: string | null;
  phone: string | null;
  recent_sessions: PortalSession[];
  upcoming_slots: PortalSlot[];
}

export interface PortalUpdate {
  display_name?: string;
  email?: string;
  phone?: string;
}

async function portalFetch<T>(
  path: string,
  portalToken: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Portal-Token": portalToken,
      ...(init?.headers as Record<string, string> | undefined),
    },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${text}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export function getPortalData(portalToken: string): Promise<PortalData> {
  return portalFetch<PortalData>("/portal", portalToken);
}

export function updatePortalProfile(
  portalToken: string,
  data: PortalUpdate,
): Promise<PortalData> {
  return portalFetch<PortalData>("/portal", portalToken, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}
