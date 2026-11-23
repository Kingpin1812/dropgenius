import { RunDetail } from "@/components/research/RunDetail";

export const metadata = { title: "Research run · DropGenius" };

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RunDetail id={id} />;
}
