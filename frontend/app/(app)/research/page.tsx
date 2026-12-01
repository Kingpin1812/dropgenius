import { ResearchHome } from "@/components/research/ResearchHome";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Research · DropGenius" };

export default async function ResearchPage() {
  const user = await requireUser();
  return <ResearchHome canRun={user.role !== "viewer"} isAdmin={user.role === "admin"} />;
}
