import "server-only";

const DEFAULT_API_URL = "http://127.0.0.1:8000";
const INVALID = "DROPGENIUS_API_URL must be an http(s) URL";

/** The FastAPI base URL (server-only; never exposed to the browser). */
export function backendUrl(): string {
  const raw = process.env.DROPGENIUS_API_URL || DEFAULT_API_URL;
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new Error(INVALID);
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") throw new Error(INVALID);
  return raw.replace(/\/+$/, "");
}
