export type StoreProduct = {
  id: string;
  name: string;
  description: string;
  price: string;
  currency: string;
  stock: number;
  image_url: string | null;
};

export type OrderLine = {
  sku: string;
  name: string;
  unit_price: string;
  quantity: number;
  line_total: string;
};

export type Order = {
  id: string;
  status: "pending" | "paid" | "shipped" | "cancelled";
  currency: string;
  total: string;
  items: OrderLine[];
  customer_name: string;
  email: string;
  address_line: string;
  city: string;
  postal_code: string;
  country: string;
  created_at: string;
  paid_at: string | null;
  shipped_at: string | null;
  cancelled_at: string | null;
};

export type AdminProduct = StoreProduct & {
  sku: string;
  status: "draft" | "published";
  source: "admin" | "integration";
  /** Sent back with an edit: a save made from an older copy is refused. */
  version: number;
  created_at: string;
  updated_at: string;
};

export type ApiKeyRow = {
  id: string;
  name: string;
  prefix: string;
  scope: "read" | "read_write";
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};
