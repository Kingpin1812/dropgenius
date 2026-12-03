import { AdminNav } from "@/components/admin/AdminNav";
import { UNREACHABLE } from "@/lib/detail";
import { requireAdmin } from "@/lib/server/session";

export const dynamic = "force-dynamic";

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  const state = await requireAdmin();
  if (state.kind === "down") {
    return (
      <main className="mx-auto max-w-xl px-4 py-16">
        <p role="alert" className="rounded-[14px] bg-danger-tint px-4 py-3 text-callout text-danger">
          {UNREACHABLE}
        </p>
      </main>
    );
  }
  return (
    <div className="min-h-screen md:pl-60">
      <AdminNav email={state.kind === "admin" ? state.email : ""} />
      <main className="mx-auto max-w-5xl px-4 py-6 md:px-10 md:py-10">{children}</main>
    </div>
  );
}
