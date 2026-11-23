"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import { ApiError, apiPost } from "@/lib/api";
import type { Run } from "@/lib/types";
import { BUTTON_PRIMARY, CARD, INPUT } from "@/lib/ui";

// Same limits as the backend (backend/app/schemas/research.py).
const MAX_TOPICS = 20;
const MIN_TOPIC = 2;
const MAX_TOPIC = 100;

function validate(useTrends: boolean, topics: string[]): string | null {
  if (!useTrends && topics.length === 0) return "Enable Google Trends or type at least one topic";
  if (topics.length > MAX_TOPICS) return `At most ${MAX_TOPICS} topics`;
  if (topics.some((t) => t.length < MIN_TOPIC || t.length > MAX_TOPIC)) {
    return `Each topic needs ${MIN_TOPIC} to ${MAX_TOPIC} characters`;
  }
  return null;
}

export function StartRunForm() {
  const router = useRouter();
  const inFlight = useRef(false); // a double click must send one request, not two
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const form = new FormData(event.currentTarget);
    const useTrends = form.get("use_trends") === "on";
    const topics = String(form.get("topics") ?? "")
      .split("\n")
      .map((t) => t.trim())
      .filter(Boolean);
    const problem = validate(useTrends, topics);
    if (problem) {
      setError(problem);
      return;
    }

    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const run = await apiPost<Run>("research/runs", {
        use_trends: useTrends,
        manual_topics: topics,
        max_candidates: Number(form.get("max_candidates")),
      });
      router.push(`/research/runs/${run.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className={`${CARD} flex flex-col gap-4`} noValidate>
      <h2 className="text-lg font-semibold">Start research</h2>
      {error && (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name="use_trends" defaultChecked className="size-4" />
        Use Google Trends
      </label>
      <label className="flex flex-col gap-1 text-sm font-medium">
        Your own topics (optional, one per line)
        <textarea name="topics" rows={3} className={`${INPUT} font-normal`} />
      </label>
      <label className="flex items-center gap-2 text-sm">
        Max candidates
        <select name="max_candidates" defaultValue="5" className={`${INPUT} py-1`}>
          {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </select>
      </label>
      <p className="text-xs text-stone-500">
        Runs take a few minutes on this computer. Only one run can be active at a time.
      </p>
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Starting…" : "Start research"}
        </button>
      </div>
    </form>
  );
}
