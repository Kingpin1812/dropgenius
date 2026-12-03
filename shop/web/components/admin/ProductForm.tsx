"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { AdminError, adminCall } from "@/lib/adminApi";
import type { AdminProduct } from "@/lib/types";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";

const PRICE = /^\d{1,10}(\.\d{1,2})?$/;
const SKU = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

type Errors = Partial<Record<"sku" | "name" | "price" | "stock" | "image_url", string>>;

function validate(v: Record<string, string>): Errors {
  const errors: Errors = {};
  if (!SKU.test(v.sku)) errors.sku = "Use letters, digits, dot, dash or underscore (up to 64)";
  if (!v.name) errors.name = "Enter a name";
  if (!PRICE.test(v.price) || Number(v.price) <= 0) errors.price = "Use a price like 999.00";
  if (!/^\d{1,7}$/.test(v.stock) || Number(v.stock) > 1_000_000) errors.stock = "Use a whole number from 0";
  if (v.image_url && !/^https?:\/\//i.test(v.image_url)) errors.image_url = "Use an http(s) link";
  return errors;
}

/** Create (no product) or edit a product. Client checks mirror the API's rules. */
export function ProductForm({ product }: { product?: AdminProduct }) {
  const router = useRouter();
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState<{ message: string; existingId?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    const v = Object.fromEntries(
      ["sku", "name", "description", "price", "stock", "status", "image_url"].map((k) => [
        k,
        String(form.get(k) ?? "").trim(),
      ]),
    );
    const found = validate(v);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    inFlight.current = true;
    setBusy(true);
    setFailure(null);
    const body = {
      sku: v.sku,
      name: v.name,
      description: v.description,
      price: v.price,
      stock: Number(v.stock),
      status: v.status === "published" ? "published" : "draft",
      image_url: v.image_url || null,
    };
    try {
      const saved = product
        ? await adminCall<AdminProduct>("PUT", `products/${product.id}`, { ...body, version: product.version })
        : await adminCall<AdminProduct>("POST", "products", body);
      if (product) router.refresh();
      else router.push(`/admin/products/${saved.id}`);
    } catch (err) {
      if (err instanceof AdminError) {
        const detail = (err.data as { detail?: { code?: string; product_id?: string } } | null)?.detail;
        setFailure({
          message: err.message,
          existingId: detail?.code === "duplicate_sku" ? detail.product_id : undefined,
        });
      } else setFailure({ message: "Something went wrong" });
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  const field = (
    name: keyof Errors | "description",
    label: string,
    input: React.ReactNode,
  ) => (
    <div className="flex flex-col gap-1 text-sm">
      <label htmlFor={`product-${name}`} className="font-medium">{label}</label>
      {input}
      {name !== "description" && errors[name] && (
        <span id={`product-${name}-error`} className="text-danger">{errors[name]}</span>
      )}
    </div>
  );
  const invalid = (name: keyof Errors) => ({
    "aria-invalid": Boolean(errors[name]),
    "aria-describedby": errors[name] ? `product-${name}-error` : undefined,
  });

  return (
    <form onSubmit={onSubmit} noValidate className={`${CARD} flex flex-col gap-4`}>
      {failure && (
        <p role="alert" className="rounded-[10px] bg-danger-tint px-3 py-2 text-sm text-danger">
          {failure.message}
          {failure.existingId && (
            <>
              {" "}
              <Link href={`/admin/products/${failure.existingId}`} className="font-medium underline">Open it</Link>
            </>
          )}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {field("sku", "SKU", <input id="product-sku" name="sku" defaultValue={product?.sku} maxLength={64} className={INPUT} {...invalid("sku")} />)}
        {field("name", "Name", <input id="product-name" name="name" defaultValue={product?.name} maxLength={200} className={INPUT} {...invalid("name")} />)}
        {field("price", "Price", <input id="product-price" name="price" inputMode="decimal" defaultValue={product?.price} className={INPUT} {...invalid("price")} />)}
        {field("stock", "Stock", <input id="product-stock" name="stock" inputMode="numeric" defaultValue={product ? String(product.stock) : "0"} className={INPUT} {...invalid("stock")} />)}
      </div>
      {field("description", "Description", <textarea id="product-description" name="description" defaultValue={product?.description} maxLength={5000} rows={4} className={INPUT} />)}
      {field("image_url", "Image link (optional)", <input id="product-image_url" name="image_url" type="url" defaultValue={product?.image_url ?? ""} maxLength={1000} className={INPUT} {...invalid("image_url")} />)}
      <div className="flex flex-col gap-1 text-sm">
        <label htmlFor="product-status" className="font-medium">Status</label>
        <select id="product-status" name="status" defaultValue={product?.status ?? "draft"} className={INPUT}>
          <option value="draft">Draft (hidden from shoppers)</option>
          <option value="published">Published (for sale)</option>
        </select>
      </div>
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Saving…" : "Save product"}
        </button>
      </div>
    </form>
  );
}
