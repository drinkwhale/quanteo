import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { usePoll } from "./usePoll";

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("usePoll", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("성공값을 돌려준다", async () => {
    const fetcher = vi.fn().mockResolvedValue("ok");
    const { result } = renderHook(() => usePoll(fetcher, 1000));
    expect(result.current).toBeNull();

    await tick(0);

    expect(result.current).toBe("ok");
  });

  it("다음 폴링이 실패하면 마지막 값을 null로 비운다", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce("ok")
      .mockRejectedValueOnce(new Error("down"));
    const { result } = renderHook(() => usePoll(fetcher, 1000));
    await tick(0);
    expect(result.current).toBe("ok");

    await tick(1000);

    expect(result.current).toBeNull();
  });

  it("언마운트 뒤 폴링을 멈춘다", async () => {
    let resolve!: (v: string) => void;
    const fetcher = vi.fn(() => new Promise<string>((r) => (resolve = r)));
    const { result, unmount } = renderHook(() => usePoll(fetcher, 1000));
    await tick(0);

    unmount();
    await act(async () => resolve("late"));
    await tick(5000);

    expect(result.current).toBeNull();
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("fetcher가 바뀐 뒤 도착한 이전 fetcher의 응답은 버린다", async () => {
    let resolveA!: (v: string) => void;
    const fetcherA = vi.fn(() => new Promise<string>((r) => (resolveA = r)));
    const fetcherB = vi.fn().mockResolvedValue("B");
    const { result, rerender } = renderHook(({ f }) => usePoll(f, 1000), {
      initialProps: { f: fetcherA as () => Promise<string> },
    });
    await tick(0);

    rerender({ f: fetcherB });
    await tick(0);
    expect(result.current).toBe("B");

    await act(async () => resolveA("A"));

    expect(result.current).toBe("B");
  });
});
