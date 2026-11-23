import { CandidateDetail } from "@/components/research/CandidateDetail";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Candidate · DropGenius" };

export default async function CandidatePage({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, user] = await Promise.all([params, requireUser()]);
  return <CandidateDetail id={id} canAct={user.role !== "viewer"} />;
}
