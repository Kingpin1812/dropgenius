export const UNREACHABLE = "Can't reach the shop. Try again in a moment.";

/** A readable message from a shop API error body: a string, {code, message}, or a list of
 * validation errors. Never echoes the raw body. */
export function detailOf(data: unknown, fallback = "Something went wrong"): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    const message = (detail as { message: unknown }).message;
    if (typeof message === "string") return message;
  }
  if (Array.isArray(detail)) return "Some details are not valid. Check them and try again.";
  return fallback;
}
