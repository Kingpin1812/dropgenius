import { SuppliersList } from "@/components/suppliers/SuppliersList";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Suppliers · DropGenius" };

export default async function SuppliersPage() {
  const user = await requireUser();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-title1 text-label">Suppliers</h1>
        <p className="mt-1 text-callout text-label-2">
          New suppliers start as Unverified. Only an admin can change that, with a reason.
        </p>
      </div>
      <SuppliersList isAdmin={user.role === "admin"} />
    </div>
  );
}
