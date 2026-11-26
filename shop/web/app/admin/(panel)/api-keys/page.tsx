import { ApiKeys } from "@/components/admin/ApiKeys";

export const metadata = { title: "API keys · DropShop admin" };

export default function ApiKeysPage() {
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">API keys</h1>
        <p className="text-sm text-stone-600">
          Keys let another app (DropGenius) read your products, and with &quot;Read and write&quot; add
          them as drafts. They can never delete anything.
        </p>
      </div>
      <ApiKeys />
    </div>
  );
}
