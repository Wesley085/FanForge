export interface Status {
  coretemp_pkg: number | null;
  acer_temps: number[];
  requested: { cpu: number; gpu: number };
  auto: boolean;
  limit_c: number;
  hard_limit_c: number;
  driver_version: string | null;
  /** True when the token this page sent is accepted for changes. */
  writable: boolean;
}

export class ApiError extends Error {
  constructor(public code: string, message: string) {
    super(message);
  }
}

// The token arrives in the URL fragment (never sent to the server or to logs) and is stripped from the
// address bar. It is remembered by this browser for this address, so a new tab opened without the fragment
// keeps working until the token stops being valid (the daemon says so through `writable`).
const KEY = "fanforge-token";
export function loadToken(): string {
  const m = /(?:^#|&)token=([^&]+)/.exec(location.hash);
  try {
    if (m) {
      localStorage.setItem(KEY, decodeURIComponent(m[1]));
      history.replaceState(null, "", location.pathname + location.search);
    }
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return m ? decodeURIComponent(m[1]) : "";
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, init);
  } catch {
    throw new ApiError("offline", "offline");
  }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(body.error ?? "unknown", body.message ?? "");
  return body as T;
}

export const getStatus = (token: string) =>
  call<Status>("/api/status", token ? { headers: { "X-FanForge-Token": token } } : undefined);

export const setFans = (token: string, cpu: number, gpu: number) =>
  call<Status>("/api/fan", {
    method: "POST",
    headers: { "X-FanForge-Token": token, "Content-Type": "application/json" },
    body: JSON.stringify({ cpu, gpu }),
  });

export const setAuto = (token: string) =>
  call<Status>("/api/auto", {
    method: "POST",
    headers: { "X-FanForge-Token": token, "Content-Type": "application/json" },
    body: "{}",
  });
