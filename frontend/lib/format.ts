/** Local, human time for an ISO timestamp. Unparseable input is returned unchanged. */
export function formatLocal(iso: string, opts: { locale?: string; timeZone?: string } = {}): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(opts.locale, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: opts.timeZone,
  }).format(date);
}

const STATUS_LABELS: Record<string, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  new: "New",
  shortlisted: "Shortlisted",
  dismissed: "Dismissed",
  approved: "Approved",
  needs_review: "Needs review",
  rejected: "Rejected",
  candidate: "Candidate",
};

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

const CONNECTOR_LABELS: Record<string, string> = {
  google_trends: "Google Trends",
  searxng: "Web search (SearXNG)",
  youtube: "YouTube",
};

export function connectorLabel(name: string): string {
  return CONNECTOR_LABELS[name] ?? name;
}

// Health states (from /research/connectors) and per-run result states share one table.
const CONNECTOR_STATUS_LABELS: Record<string, string> = {
  configured: "Ready",
  available: "Ready",
  not_configured: "Not configured",
  unavailable: "Unavailable",
  success: "OK",
  partial: "Partial results",
  error: "Error",
};

export function connectorStatusLabel(status: string): string {
  return CONNECTOR_STATUS_LABELS[status] ?? status;
}
