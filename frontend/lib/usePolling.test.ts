// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./api";
import { usePolling } from "./usePolling";

type R = { status: string };
const done = (r: R) => r.status === "completed" || r.status === "failed";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("usePolling", () => {
  it("polls while running and stops when completed", async () => {
    const load = vi
      .fn<() => Promise<R>>()
      .mockResolvedValueOnce({ status: "queued" })
      .mockResolvedValueOnce({ status: "running" })
      .mockResolvedValue({ status: "completed" });
    const { result } = renderHook(() => usePolling(load, { intervalMs: 3000, stopWhen: done }));

    await tick(0);
    expect(load).toHaveBeenCalledTimes(1);
    await tick(3000);
    expect(load).toHaveBeenCalledTimes(2);
    await tick(3000);
    expect(load).toHaveBeenCalledTimes(3);
    expect(result.current.data).toEqual({ status: "completed" });
    await tick(10_000);
    expect(load).toHaveBeenCalledTimes(3);
  });

  it("stops polling on unmount", async () => {
    const load = vi.fn<() => Promise<R>>().mockResolvedValue({ status: "running" });
    const { unmount } = renderHook(() => usePolling(load, { intervalMs: 3000, stopWhen: done }));
    await tick(0);
    unmount();
    await tick(10_000);
    expect(load).toHaveBeenCalledTimes(1);
  });

  it("never overlaps calls: waits for the answer before scheduling the next", async () => {
    let resolveFirst: (r: R) => void = () => {};
    const load = vi
      .fn<() => Promise<R>>()
      .mockImplementationOnce(() => new Promise<R>((resolve) => (resolveFirst = resolve)))
      .mockResolvedValue({ status: "running" });
    renderHook(() => usePolling(load, { intervalMs: 3000, stopWhen: done }));
    await tick(10_000); // first answer still pending
    expect(load).toHaveBeenCalledTimes(1);
    resolveFirst({ status: "running" });
    await tick(3000);
    expect(load).toHaveBeenCalledTimes(2);
  });

  it("keeps polling through a busy (504) or unreachable (503) server and recovers", async () => {
    // Review finding: polling stopped on the first timeout during a live run.
    const load = vi
      .fn<() => Promise<R>>()
      .mockRejectedValueOnce(new ApiError(504, "busy"))
      .mockRejectedValueOnce(new ApiError(503, "down"))
      .mockResolvedValue({ status: "completed" });
    const { result } = renderHook(() => usePolling(load, { intervalMs: 3000, stopWhen: done }));
    await tick(0);
    expect(result.current.error?.message).toBe("busy");
    await tick(6000); // backoff: 2 x interval after the first failure
    expect(load).toHaveBeenCalledTimes(2);
    expect(result.current.error?.message).toBe("down");
    await tick(12_000); // 4 x interval after the second
    expect(load).toHaveBeenCalledTimes(3);
    expect(result.current.error).toBeUndefined();
    expect(result.current.data).toEqual({ status: "completed" });
  });

  it("stops on error until retry", async () => {
    const load = vi
      .fn<() => Promise<R>>()
      .mockRejectedValueOnce(new ApiError(404, "Research run not found"))
      .mockResolvedValue({ status: "completed" });
    const { result } = renderHook(() => usePolling(load, { intervalMs: 3000, stopWhen: done }));
    await tick(0);
    expect(result.current.error?.message).toBe("Research run not found");
    await tick(60_000); // a real error (4xx) is not retried automatically
    expect(load).toHaveBeenCalledTimes(1);
    act(() => result.current.retry());
    await tick(0);
    expect(load).toHaveBeenCalledTimes(2);
    expect(result.current.error).toBeUndefined();
    expect(result.current.data).toEqual({ status: "completed" });
  });
});
