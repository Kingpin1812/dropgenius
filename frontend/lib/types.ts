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
