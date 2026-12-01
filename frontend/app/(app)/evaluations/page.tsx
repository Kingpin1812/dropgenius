import { EvalsHome } from "@/components/evals/EvalsHome";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Evaluations · DropGenius" };

export default async function EvaluationsPage() {
  const user = await requireUser();
  return <EvalsHome isAdmin={user.role === "admin"} />;
}
