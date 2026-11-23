/** The backend's `{detail: "..."}` message when it is plain text, else the fallback.
 * (Validation errors send a list of objects; those are never shown raw.) */
export function detailOf(data: unknown, fallback: string): string {
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) return detail;
  }
  return fallback;
}

export const UNREACHABLE = "Can't reach the DropGenius server. Is it running?";
