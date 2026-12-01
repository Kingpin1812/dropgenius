import "server-only";

// Exactly the backend calls the dashboard needs. Anything else (users, AI extraction,
// login itself, other methods) never leaves this server. IDs are lowercase UUIDs, as
// the backend returns them.
const ID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

const RULES: Record<string, RegExp[]> = {
  GET: [
    /^auth\/me$/,
    /^research\/connectors$/,
    /^cache\/status$/,
    /^analytics\/(summary|sync)$/,
    /^research\/runs$/,
    new RegExp(`^research/runs/${ID}$`),
    new RegExp(`^research/runs/${ID}/candidates$`),
    new RegExp(`^research/candidates/${ID}$`),
    /^products$/,
    new RegExp(`^products/${ID}$`),
    new RegExp(`^products/${ID}/(offers|comparison|supplier-leads|validations|listing|marketing)$`),
    new RegExp(`^products/${ID}/marketing/(product_copy|social|email|ad)/history$`),
    /^store\/status$/,
    /^suppliers$/,
    /^pricing\/assumptions$/,
    /^workflows$/,
    new RegExp(`^workflows/${ID}$`),
    /^approvals$/,
    new RegExp(`^approvals/${ID}$`),
    /^evals\/datasets$/,
    /^evals\/runs$/,
    new RegExp(`^evals/runs/${ID}$`),
  ],
  POST: [
    /^research\/runs$/,
    /^cache\/research\/clear$/,
    /^analytics\/sync$/,
    new RegExp(`^research/candidates/${ID}/(shortlist|dismiss)$`),
    new RegExp(`^products/${ID}/offers(/import)?$`),
    new RegExp(`^offers/${ID}/prefer$`),
    new RegExp(`^suppliers/${ID}/verification$`),
    new RegExp(`^products/${ID}/(validations|decision)$`),
    /^workflows\/product-pipeline$/,
    new RegExp(`^workflows/${ID}/resume$`),
    new RegExp(`^approvals/${ID}/decision$`),
    new RegExp(`^products/${ID}/listing/publish$`),
    new RegExp(`^products/${ID}/marketing/(drafts|generate)$`),
    new RegExp(`^marketing/drafts/${ID}/review$`),
    /^evals\/runs$/,
  ],
  PUT: [/^pricing\/assumptions$/, new RegExp(`^products/${ID}/listing$`)],
};

export function isAllowed(method: string, path: string): boolean {
  return (RULES[method] ?? []).some((rule) => rule.test(path));
}
