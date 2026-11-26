import { ApprovalsList } from "@/components/workflows/ApprovalsList";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Approvals · DropGenius" };

export default async function ApprovalsPage() {
  const user = await requireUser();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Approvals</h1>
        <p className="text-sm text-stone-600">
          Actions that wait for a human. Nothing happens until an admin approves exactly what is shown.
        </p>
      </div>
      <ApprovalsList isAdmin={user.role === "admin"} />
    </div>
  );
}
