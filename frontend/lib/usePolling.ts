"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "./api";

const TRANSIENT = new Set([503, 504]);
const MAX_BACKOFF_MS = 30_000;

export type PollingState<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  retry: () => void;
};

/**
 * Load now, then again every `intervalMs` until `stopWhen(data)` is true.
 * - The next call is scheduled only after the previous answer: calls never overlap.
 * - Stops on unmount (no requests continue in the background).
 * - Busy/unreachable (503/504): keeps trying with backoff. Other errors: stops until `retry()`.
 */
export function usePolling<T>(
  load: () => Promise<T>,
  opts: { intervalMs: number; stopWhen: (value: T) => boolean },
): PollingState<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [attempt, setAttempt] = useState(0);
  // Latest callbacks without restarting the loop on every render.
  const loadRef = useRef(load);
  const stopRef = useRef(opts.stopWhen);
  useEffect(() => {
    loadRef.current = load;
    stopRef.current = opts.stopWhen;
  });

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    let failures = 0;
    const run = async () => {
      try {
        const value = await loadRef.current();
        if (!live) return;
        failures = 0;
        setData(value);
        setError(undefined);
        if (!stopRef.current(value)) timer = setTimeout(run, opts.intervalMs);
      } catch (err) {
        if (!live) return;
        const apiError = err instanceof ApiError ? err : new ApiError(500, "Something went wrong");
        setError(apiError);
        // Busy (504) or unreachable (503) is usually temporary: keep trying, backing off
        // (2x, 4x, … the interval, at most MAX_BACKOFF_MS). Other errors wait for retry().
        if (TRANSIENT.has(apiError.status)) {
          failures += 1;
          const delay = Math.min(opts.intervalMs * 2 ** failures, MAX_BACKOFF_MS);
          timer = setTimeout(run, delay);
        }
      }
    };
    void run();

    return () => {
      live = false;
      if (timer) clearTimeout(timer);
    };
  }, [attempt, opts.intervalMs]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { data, error, retry };
}
