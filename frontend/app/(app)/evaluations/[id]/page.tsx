import { EvalRunDetail } from "@/components/evals/EvalRunDetail";

export const metadata = { title: "Evaluation · DropGenius" };

export default async function EvaluationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <EvalRunDetail id={id} />;
}
