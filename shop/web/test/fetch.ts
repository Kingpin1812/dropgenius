import { vi } from "vitest";

type Reply = { status?: number; body?: unknown } | (() => Promise<Response>);

/**
 * Stub `fetch` with replies keyed by "METHOD /path" (path without the query string).
 * Unknown routes fail the test loudly. Returns the mock so tests can count calls.
 */
export function routeFetch(routes: Record<string, Reply>) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const key = `${init?.method ?? "GET"} ${url.split("?")[0]}`;
    const reply = routes[key];
    if (!reply) throw new Error(`Unexpected fetch: ${key}`);
    if (typeof reply === "function") return reply();
    return Response.json(reply.body ?? null, { status: reply.status ?? 200 });
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

export function callsTo(mock: ReturnType<typeof routeFetch>, key: string): number {
  return mock.mock.calls.filter(([input, init]) => {
    const url = typeof input === "string" ? input : input.toString();
    return `${init?.method ?? "GET"} ${url.split("?")[0]}` === key;
  }).length;
}
