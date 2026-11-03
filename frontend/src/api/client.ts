const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";

function getToken(): string | null {
  return localStorage.getItem("access_token");
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json() as Record<string, unknown>;
      if (typeof body.detail === "string") message = body.detail;
      else if (typeof body.title === "string") message = body.title;
    } catch { /* ignore */ }
    throw new Error(message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

// Plain `<a href>` navigation never carries the Authorization header (the JWT
// lives in localStorage, not a cookie), so protected downloads must be fetched
// as a blob and saved via a throwaway object URL instead.
export async function apiDownload(path: string, filename: string): Promise<void> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { headers });
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json() as Record<string, unknown>;
      if (typeof body.detail === "string") message = body.detail;
      else if (typeof body.title === "string") message = body.title;
    } catch { /* ignore */ }
    throw new Error(message);
  }

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// `FormData` uploads must not set a JSON Content-Type (the browser needs to
// attach its own multipart boundary), so this bypasses apiFetch's default header.
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { method: "POST", body: form, headers });
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json() as Record<string, unknown>;
      if (typeof body.detail === "string") message = body.detail;
      else if (typeof body.title === "string") message = body.title;
    } catch { /* ignore */ }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}
