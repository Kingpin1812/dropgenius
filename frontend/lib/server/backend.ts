import "server-only";

import { backendUrl } from "./config";

export type BackendResult = { status: number; data: unknown };

export type BackendInit = {
  method: "GET" | "POST" | "PUT";
  token?: string;
  body?: unknown;
  /** Query string including the leading "?", already filtered by the caller. */
  search?: string;
};

export const UNREACHABLE = "Can't reach the DropGenius server. Is it running?";
export const UNEXPECTED = "Unexpected response from the server";
const SLOW_READ = "The server is busy and did not answer in time. Still trying…";
// A write that timed out may still have happened on the server: say so.
const SLOW_WRITE =
  "The server took too long to answer. It may still have done it: check before trying again.";
const TIMEOUT_MS = 15_000;
// AI drafting calls the CPU-only model once per channel (about 30 s each), so it gets longer.
const SLOW_PATHS: [RegExp, number][] = [[/^products\/[^/]+\/marketing\/generate$/, 600_000]];

function timeoutFor(path: string): number {
  return SLOW_PATHS.find(([pattern]) => pattern.test(path))?.[1] ?? TIMEOUT_MS;
}

/**
 * Call the FastAPI backend from the Next.js server. Never throws for network or
 * response problems: they become a status plus a `{detail}` message the UI can show.
 */
export async function callBackend(path: string, init: BackendInit): Promise<BackendResult> {
  const clean = path.replace(/^\/+/, "");
  const url = `${backendUrl()}/api/v1/${clean}${init.search ?? ""}`;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.token) headers.Authorization = `Bearer ${init.token}`;
  let body: string | undefined;
  if (init.body !== undefined) {
    headers["Content-Type"] = "application/json; charset=utf-8";
    body = JSON.stringify(init.body);
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method: init.method,
      headers,
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutFor(clean)),
    });
  } catch (error) {
    // A timeout means "busy" (e.g. the CPU-only model is working), not "not running".
    if (error instanceof Error && error.name === "TimeoutError") {
      return { status: 504, data: { detail: init.method === "GET" ? SLOW_READ : SLOW_WRITE } };
    }
    return { status: 503, data: { detail: UNREACHABLE } };
  }

  if (response.status === 204) return { status: 204, data: null };
  const text = await response.text();
  try {
    return { status: response.status, data: JSON.parse(text) as unknown };
  } catch {
    return { status: response.status, data: { detail: UNEXPECTED } };
  }
}
