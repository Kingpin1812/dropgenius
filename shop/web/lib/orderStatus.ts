import type { Order } from "./types";

export const STATUS_LABEL: Record<Order["status"], string> = {
  pending: "Waiting for payment",
  paid: "Paid (test)",
  shipped: "Shipped",
  cancelled: "Cancelled",
};
