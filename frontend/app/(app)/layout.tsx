import { redirect } from "next/navigation";

import { AppNav } from "@/components/AppNav";
import { BackendDown } from "@/components/BackendDown";
import { getSessionState } from "@/lib/server/session";

/** Every page inside (app) needs a logged-in user; others are sent to /login.
 * The layout handles "backend down" itself: (app)/error.tsx cannot catch errors
 * thrown by this layout (Next.js error boundaries wrap the segment's children only). */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const session = await getSessionState();
  if (session.kind === "down") return <BackendDown message={session.message} />;
  if (session.kind === "anonymous") redirect("/login");
  const { user } = session;

  return (
    <div className="min-h-screen md:pl-60">
      <AppNav email={user.email} role={user.role} />
      <main className="mx-auto max-w-5xl px-4 py-6 md:px-10 md:py-10">{children}</main>
    </div>
  );
}
