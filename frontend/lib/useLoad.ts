"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError } from "./api";

export type LoadState<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  loading: boolean;
  retry: () => void;
};

/** Load once on mount (and on retry); ignores answers that arrive after unmount. */
export function useLoad<T>(load: () => Promise<T>): LoadState<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let live = true;
    load()
      .then((value) => {
        if (!live) return;
        setData(value);
        setError(undefined);
      })
      .catch((err: unknown) => {
        if (!live) return;
        setError(err instanceof ApiError ? err : new ApiError(500, "Something went wrong"));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
    // `load` is expected to be stable per component; `attempt` re-runs it on retry.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  const retry = useCallback(() => {
    setLoading(true);
    setAttempt((n) => n + 1);
  }, []);

  return { data, error, loading, retry };
}
