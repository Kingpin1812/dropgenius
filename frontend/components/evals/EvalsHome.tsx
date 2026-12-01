"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Time } from "@/components/ui/Time";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import type { EvalAgent, EvalRun } from "@/lib/types";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";
import { useLoad } from "@/lib/useLoad";

import { GateBadge } from "./GateBadge";
import { AGENT_LABEL, MODE_LABEL } from "./labels";

const AGENTS: EvalAgent[] = ["product_extraction", "trend_candidates", "marketing_copy"];

function StartEvalForm({ onStarted }: { onStarted: (run: EvalRun) => void }) {
  const [mode, setMode] = useState<"replay" | "live">("replay");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      onStarted(await apiPost<EvalRun>("evals/runs", { agent: String(form.get("agent")), mode }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className={`${CARD} flex flex-col gap-3`} aria-labelledby="start-eval-heading">
      <h2 id="start-eval-heading" className="font-semibold">Run an evaluation</h2>
      {error && <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      <div className="flex flex-wrap gap-4">
        <label className="flex flex-col gap-1 text-sm font-medium">
          Agent
          <select name="agent" defaultValue="marketing_copy" className={INPUT}>
            {AGENTS.map((a) => (
              <option key={a} value={a}>{AGENT_LABEL[a]}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Mode
          <select name="mode" value={mode} onChange={(e) => setMode(e.target.value as "replay" | "live")} className={INPUT}>
            <option value="replay">{MODE_LABEL.replay}</option>
            <option value="live">{MODE_LABEL.live}</option>
          </select>
        </label>
      </div>
      <p className="text-sm text-stone-600">
        {mode === "live"
          ? "Uses your local AI model and takes several minutes. Nothing is published or saved to products."
          : "Checks the saved model answers against the release gate. Instant and free."}
      </p>
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Starting…" : "Run evaluation"}
        </button>
      </div>
    </form>
  );
}

/** Evaluations: how well the AI agents do on fixed test cases, and whether a change
 * would block release. Anyone can read; only admins start a run. */
export function EvalsHome({ isAdmin }: { isAdmin: boolean }) {
  const { data, error, loading, retry } = useLoad(() => apiGet<EvalRun[]>("evals/runs?limit=30"));
  const [started, setStarted] = useState<EvalRun | null>(null);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Evaluations</h1>
        <p className="text-sm text-stone-600">
          Fixed test cases for each AI agent, scored by fixed rules. A drop on a critical case blocks release.
        </p>
      </div>
      {isAdmin && (
        <StartEvalForm
          onStarted={(run) => {
            setStarted(run);
            retry();
          }}
        />
      )}
      {started && (
        <p role="status" className={`${CARD} text-sm text-stone-700`}>
          Evaluation {started.status === "running" ? "started" : "finished"}:{" "}
          <Link href={`/evaluations/${started.id}`} className="font-medium underline underline-offset-2">
            open it
          </Link>
          .
        </p>
      )}
      <section aria-labelledby="eval-runs-heading" className="flex flex-col gap-3">
        <h2 id="eval-runs-heading" className="text-lg font-semibold">Recent runs</h2>
        {error && <ErrorPanel message={error.message} onRetry={retry} />}
        {!error && loading && !data && <p className="text-sm text-stone-500">Loading runs…</p>}
        {!error && data && data.length === 0 && (
          <p className={`${CARD} text-sm text-stone-600`}>No evaluations yet.</p>
        )}
        {!error && data && data.length > 0 && (
          <ul className="flex flex-col divide-y divide-stone-200 rounded-lg border border-stone-200 bg-white">
            {data.map((run) => (
              <li key={run.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3">
                <Link
                  href={`/evaluations/${run.id}`}
                  className="min-w-0 flex-1 truncate font-medium text-stone-900 underline-offset-2 hover:underline"
                >
                  {AGENT_LABEL[run.agent]}
                </Link>
                <span className="text-sm text-stone-600">{MODE_LABEL[run.mode]}</span>
                <StatusBadge status={run.status} />
                <GateBadge run={run} />
                <span className="text-sm text-stone-500">
                  <Time iso={run.started_at} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
