import { CheckoutForm } from "@/components/store/CheckoutForm";

export const metadata = { title: "Checkout · DropShop" };

export default function CheckoutPage() {
  return (
    <div className="flex max-w-xl flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">Checkout</h1>
      <CheckoutForm />
    </div>
  );
}
