import { ApprovalsList } from "@/components/workflows/ApprovalsList";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Approvals · DropGenius" };

export default async function ApprovalsPage() {
  const user = await requireUser();
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-title1 text-label">Approvals</h1>
        <p className="mt-1 text-callout text-label-2">
          Actions that wait for a human. Nothing happens until an admin approves exactly what is shown.
        </p>
      </div>
      <ApprovalsList isAdmin={user.role === "admin"} />
    </div>
  );
}
