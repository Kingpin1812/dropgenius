import "server-only";

// Exactly the admin API calls this website needs; anything else never leaves this server.
const ID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

const RULES: Record<string, RegExp[]> = {
  GET: [
    /^me$/,
    /^products$/,
    new RegExp(`^products/${ID}$`),
    /^orders$/,
    new RegExp(`^orders/${ID}$`),
    /^api-keys$/,
  ],
  POST: [/^products$/, new RegExp(`^orders/${ID}/(ship|cancel)$`), /^api-keys$/],
  PUT: [new RegExp(`^products/${ID}$`)],
  DELETE: [new RegExp(`^products/${ID}$`), new RegExp(`^api-keys/${ID}$`)],
};

export function isAllowed(method: string, path: string): boolean {
  return (RULES[method] ?? []).some((rule) => rule.test(path));
}
