import { PricingSettings } from "@/components/validation/PricingSettings";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Pricing settings · DropGenius" };

export default async function PricingSettingsPage() {
  const user = await requireUser();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Pricing settings</h1>
        <p className="text-sm text-stone-600">
          Used to work out each product&apos;s costs and margin. Plain calculation, no AI.
          {user.role !== "admin" && " Only an admin can change these."}
        </p>
      </div>
      <PricingSettings isAdmin={user.role === "admin"} />
    </div>
  );
}
