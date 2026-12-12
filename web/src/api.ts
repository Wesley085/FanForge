export interface Status {
  coretemp_pkg: number | null;
  acer_temps: number[];
  requested: { cpu: number; gpu: number };
  auto: boolean;
  limit_c: number;
  hard_limit_c: number;
  driver_version: string | null;
}

export class ApiError extends Error {
  constructor(public code: string, message: string) {
    super(message);
  }
}

// The token travels in the URL fragment (never sent to the server or to logs). Keep it
// for this tab only and strip it from the address bar.
const KEY = "fanforge-token";
export function loadToken(): string {
  const m = /(?:^#|&)token=([^&]+)/.exec(location.hash);
  if (m) {
    sessionStorage.setItem(KEY, decodeURIComponent(m[1]));
    history.replaceState(null, "", location.pathname + location.search);
  }
  return sessionStorage.getItem(KEY) ?? "";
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

export const getStatus = () => call<Status>("/api/status");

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
