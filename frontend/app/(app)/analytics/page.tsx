import { AnalyticsHome } from "@/components/analytics/AnalyticsHome";
import { requireUser } from "@/lib/server/session";

export const metadata = { title: "Analytics · DropGenius" };

export default async function AnalyticsPage() {
  const user = await requireUser();
  return <AnalyticsHome canSync={user.role !== "viewer"} />;
}
