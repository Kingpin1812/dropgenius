"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "./api";

export type PollingState<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  retry: () => void;
};

/**
 * Load now, then again every `intervalMs` until `stopWhen(data)` is true.
 * - The next call is scheduled only after the previous answer: calls never overlap.
 * - Stops on unmount (no requests continue in the background).
 * - Stops on error until `retry()`.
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

    const run = async () => {
      try {
        const value = await loadRef.current();
        if (!live) return;
        setData(value);
        setError(undefined);
        if (!stopRef.current(value)) timer = setTimeout(run, opts.intervalMs);
      } catch (err) {
        if (!live) return;
        setError(err instanceof ApiError ? err : new ApiError(500, "Something went wrong"));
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
