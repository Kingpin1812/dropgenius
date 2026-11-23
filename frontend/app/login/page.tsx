import { redirect } from "next/navigation";

import { LoginForm } from "@/components/LoginForm";
import { getCurrentUser } from "@/lib/server/session";

export const metadata = { title: "Log in · DropGenius" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ expired?: string }>;
}) {
  // Backend down: still show the form; submitting it explains the problem.
  const user = await getCurrentUser().catch(() => null);
  if (user) redirect("/research");
  const { expired } = await searchParams;

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-6 px-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">DropGenius</h1>
        <p className="text-sm text-stone-600">Log in to review product research.</p>
      </div>
      <LoginForm expired={expired === "1"} />
    </main>
  );
}
