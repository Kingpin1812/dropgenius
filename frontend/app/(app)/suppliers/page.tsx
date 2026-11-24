import { SuppliersList } from "@/components/suppliers/SuppliersList";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Suppliers · DropGenius" };

export default async function SuppliersPage() {
  const user = await requireUser();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Suppliers</h1>
        <p className="text-sm text-stone-600">
          New suppliers start as Unverified. Only an admin can change that, with a reason.
        </p>
      </div>
      <SuppliersList isAdmin={user.role === "admin"} />
    </div>
  );
}
