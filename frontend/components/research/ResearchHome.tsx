"use client";

import { CachePanel } from "./CachePanel";
import { RunsList } from "./RunsList";
import { SourcesPanel } from "./SourcesPanel";
import { StartRunForm } from "./StartRunForm";

/** Research landing page. Viewers can read runs; only admins/operators start them
 * (the backend enforces this too, and source health is admin/operator-only). */
export function ResearchHome({ canRun, isAdmin = false }: { canRun: boolean; isAdmin?: boolean }) {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Product research</h1>
        <p className="text-sm text-stone-600">
          Candidates come from public trend and search data. A trend is not proof of sales.
        </p>
      </div>
      {canRun && (
        <div className="grid gap-6 md:grid-cols-[2fr_1fr]">
          <StartRunForm />
          <SourcesPanel />
        </div>
      )}
      {isAdmin && <CachePanel />}
      <RunsList />
    </div>
  );
}
