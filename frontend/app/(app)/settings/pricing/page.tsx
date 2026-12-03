import { PricingSettings } from "@/components/validation/PricingSettings";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Pricing settings · DropGenius" };

export default async function PricingSettingsPage() {
  const user = await requireUser();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-title1 text-label">Pricing settings</h1>
        <p className="mt-1 text-callout text-label-2">
          Used to work out each product&apos;s costs and margin. Plain calculation, no AI.
          {user.role !== "admin" && " Only an admin can change these."}
        </p>
      </div>
      <PricingSettings isAdmin={user.role === "admin"} />
    </div>
  );
}
