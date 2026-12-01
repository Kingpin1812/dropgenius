// Mirrors the FastAPI response models (backend/app/schemas). Field names match exactly.

export type Role = "admin" | "operator" | "viewer";

export type User = { id: string; email: string; role: Role; is_active: boolean };

export type RunStatus = "queued" | "running" | "completed" | "failed";

export type Run = {
  id: string;
  status: RunStatus;
  params: Record<string, unknown>;
  connector_status: Record<string, string>;
  warnings: string[];
  error: string | null;
  trace_id: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  candidate_count: number;
};

export type Candidate = {
  id: string;
  run_id: string;
  name: string;
  origin: "trend" | "manual";
  score: number;
  score_breakdown: Record<string, number>;
  score_version: string;
  confidence: "low" | "medium" | "high";
  warnings: string[];
  status: string;
  product_id: string | null;
  evidence_count: number;
};

export type Evidence = {
  connector: string;
  title: string;
  url: string;
  snippet: string | null;
  published_at: string | null;
  retrieved_at: string;
  metrics: Record<string, unknown>;
};

export type CandidateDetail = Candidate & { evidence: Evidence[] };

export type ConnectorHealth = {
  name: string;
  status: "configured" | "available" | "not_configured" | "unavailable";
  detail: string;
};

export type Product = {
  id: string;
  name: string;
  category: string | null;
  description: string | null;
  status: string;
  created_at: string;
  /** Set only when an admin-approved "mark ready for listing" action ran. */
  ready_for_listing_at?: string | null;
};

export type VerificationStatus = "unverified" | "partially_verified" | "verified";

export type Supplier = {
  id: string;
  name: string;
  website: string | null;
  country: string | null;
  verification_status: VerificationStatus;
  created_at: string;
};

/** Money values are exact decimal strings from the backend ("1299.50"); null = unknown. */
export type Offer = {
  id: string;
  product_id: string;
  supplier: Supplier;
  source: string;
  product_match: string;
  unit_price: string | null;
  currency: string | null;
  moq: number | null;
  shipping_cost: string | null;
  shipping_destination: string | null;
  delivery_min_days: number | null;
  delivery_max_days: number | null;
  return_policy: string | null;
  rating: string | null;
  rating_count: number | null;
  source_url: string | null;
  quoted_at: string | null;
  expires_at: string | null;
  notes: string | null;
  is_preferred: boolean;
  created_at: string;
};

export type ComparedOffer = {
  offer_id: string;
  landed_cost: string | null;
  currency: string | null;
  rank: number | null;
  missing: string[];
  confidence: "low" | "medium" | "high";
  reasons: string[];
};

export type Comparison = {
  version: string;
  currencies: string[];
  offers: { offer: Offer; compared: ComparedOffer }[];
};

export type Leads = { status: string; warnings: string[]; query: string; leads: Evidence[] };

export type RowError = { row: number; field: string | null; message: string };

export type ImportResult = {
  rows: number;
  created: number;
  errors: RowError[];
  preview: Record<string, unknown>[];
};

/** Pricing settings. Rates are exact fraction strings ("0.1800" = 18%); null = unknown. */
export type Assumptions = {
  id: string;
  currency: string;
  price_includes_tax: boolean;
  tax_rate: string | null;
  duty_rate: string | null;
  return_rate: string | null;
  payment_fee_rate: string;
  payment_fee_fixed: string;
  store_fee_rate: string;
  packaging_cost: string;
  fulfillment_cost: string;
  ad_cost_per_order: string | null;
  target_margin: string;
  created_at: string;
};

/** A frozen calculation from the backend. Values are exact strings; null = unknown. */
export type Validation = {
  id: string;
  product_id: string;
  offer: { id: string; supplier_name: string; product_match: string };
  assumptions_id: string;
  selling_price: string;
  pricing_version: string;
  risk_version: string;
  inputs: Record<string, string | boolean | null>;
  results: Record<string, string | null>;
  formulas: Record<string, string>;
  missing: string[];
  /** Every input known, but no price can break even: shown as "Not reachable". */
  unreachable: string[];
  reasons: string[];
  recommendation: string;
  /** An admin decision was kept: this calculation did not change the product status. */
  override_kept: boolean;
  created_at: string;
};

export type WorkflowRun = {
  id: string;
  kind: string;
  product_id: string;
  status: "running" | "waiting_input" | "waiting_approval" | "completed" | "failed" | string;
  waiting_for: string | null;
  message: string | null;
  outcome: string | null;
  error: string | null;
  selling_price: string | null;
  approval_id: string | null;
  created_at: string;
  updated_at: string;
};

/** A proposed action waiting for a human; the decision must quote `payload_hash`. */
export type ApprovalRow = {
  id: string;
  run_id: string;
  action_type: string;
  payload: Record<string, unknown>;
  payload_hash: string;
  status: string;
  decided_at: string | null;
  reason: string | null;
  executed_at: string | null;
  outcome: string | null;
  created_at: string;
};

export type StoreStatus = {
  provider: string;
  configured: boolean;
  reachable: boolean;
  scope: string | null;
  currency: string | null;
  writes: "live" | "dry_run";
  message: string;
  web_url: string;
};

export type ListingFields = {
  sku: string;
  title: string;
  description: string;
  price: string | null;
  stock: number;
  image_url: string | null;
};

/** What a product will look like in DropShop. It is sent only after an admin approves. */
export type Listing = ListingFields & {
  id: string;
  product_id: string;
  price: string;
  status: "draft" | "pending_approval" | "published" | "dry_run" | "failed";
  store_name: string | null;
  store_product_id: string | null;
  store_url: string | null;
  published_at: string | null;
  error: string | null;
  updated_at: string;
};

export type ListingView = { listing: Listing | null; suggestion: ListingFields | null };

export type MarketingChannel = "product_copy" | "social" | "email" | "ad";

export type MarketingFinding = {
  rule: string;
  severity: "block" | "warn";
  message: string;
  excerpt: string;
};

/** One version of marketing copy. Drafts only: nothing is ever posted. */
export type MarketingDraft = {
  id: string;
  product_id: string;
  channel: MarketingChannel;
  version: number;
  content: Record<string, string | string[]>;
  key_facts: string[];
  findings: MarketingFinding[];
  blocked: boolean;
  rules_version: string;
  source: "ai" | "manual";
  model: string | null;
  prompt_version: string | null;
  status: "draft" | "approved" | "rejected";
  reviewed_at: string | null;
  review_reason: string | null;
  created_at: string;
};

export type EvalAgent = "product_extraction" | "trend_candidates" | "marketing_copy";

export type EvalMetric = { passed: number; total: number; rate: number };

export type EvalComparisonRow = {
  metric: string;
  baseline_rate: number | null;
  current_rate: number | null;
  min_rate: number | null;
  critical: boolean;
  status: "ok" | "improved" | "regressed" | "below_min" | "missing";
};

export type EvalCase = {
  case_id: string;
  critical: boolean;
  passed: boolean;
  error: string | null;
  output_excerpt: string;
  metrics: { name: string; passed: boolean; detail: string }[];
};

/** One evaluation run of an AI agent against its test cases (Phase 9). */
export type EvalRun = {
  id: string;
  agent: EvalAgent;
  dataset_version: string;
  dataset_sha256: string;
  prompt_version: string;
  model: string;
  mode: "live" | "replay";
  status: "running" | "completed" | "failed";
  error: string | null;
  blocking: boolean | null;
  metrics: Record<string, EvalMetric>;
  case_count: number;
  failed_cases: { case_id: string; critical: boolean; metrics: string[] }[];
  started_at: string;
  finished_at: string | null;
};

export type EvalRunDetail = EvalRun & {
  comparison: { rows: EvalComparisonRow[]; reasons: string[]; blocking: boolean } | null;
  cases: EvalCase[];
};

/** Sales report (Phase 11a): every number computed by the backend with Decimal. */
export type AnalyticsSummary = {
  summary: {
    days: number;
    start: string;
    end: string;
    currencies: {
      currency: string;
      paid_orders: number;
      revenue: string;
      average_order_value: string | null;
      units: number;
      cancelled: number;
      cancel_rate: string | null;
      unpaid_expired: number;
      pending: number;
      previous_paid_orders: number;
      previous_revenue: string;
      revenue_change_pct: string | null;
    }[];
    products: {
      sku: string;
      name: string;
      currency: string;
      units: number;
      revenue: string;
      net_revenue: string | null;
      landed_cost: string | null;
      cost_from: string | null;
      gross_margin: string | null;
      margin_rate: string | null;
      unknown_reason: "no_listing" | "no_cost" | "other_currency" | "no_tax_rate" | null;
    }[];
    countries: { country: string; paid_orders: number }[];
    notes: { kind: "fact" | "hypothesis"; text: string }[];
  };
  marketing: Record<string, Record<string, number>>;
  ads_connected: boolean;
  last_synced_at: string | null;
  revenue_basis: string;
};
