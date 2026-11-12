import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { BotStatus } from "../api/types";
import { useStatus } from "./useStatus";

vi.mock("../api/client", () => ({ api: { getStatus: vi.fn() } }));

const RUNNING: BotStatus = {
  running: true,
  halt_level: "none",
  env: "vps",
  market: "domestic",
  uptime_seconds: 60,
  started_at: null,
};

// 폴링 한 번(마이크로태스크 포함)을 진행시킨다
async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useStatus", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.mocked(api.getStatus).mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("성공하면 isStale=false, lastOkAt은 숫자다", async () => {
    vi.mocked(api.getStatus).mockResolvedValue(RUNNING);
    const { result } = renderHook(() => useStatus(1000));
    await tick(0);

    expect(result.current.status).toEqual(RUNNING);
    expect(result.current.isStale).toBe(false);
    expect(typeof result.current.lastOkAt).toBe("number");
  });

  it("성공 후 실패하면 마지막 값을 유지하되 isStale=true, error 문자열을 돌려준다", async () => {
    vi.mocked(api.getStatus).mockResolvedValueOnce(RUNNING);
    const { result } = renderHook(() => useStatus(1000));
    await tick(0);
    const okAt = result.current.lastOkAt;

    vi.mocked(api.getStatus).mockRejectedValue(new Error("503"));
    await tick(1000);

    expect(result.current.status).toEqual(RUNNING);
    expect(result.current.isStale).toBe(true);
    expect(result.current.error).toBe("503");
    expect(result.current.lastOkAt).toBe(okAt);
  });

  it("실패 후 다시 성공하면 isStale=false, error=null로 돌아온다", async () => {
    vi.mocked(api.getStatus).mockRejectedValueOnce(new Error("down"));
    const { result } = renderHook(() => useStatus(1000));
    await tick(0);
    expect(result.current.isStale).toBe(true);
    expect(result.current.lastOkAt).toBeNull();

    vi.mocked(api.getStatus).mockResolvedValue(RUNNING);
    await tick(1000);

    expect(result.current.isStale).toBe(false);
    expect(result.current.error).toBeNull();
    expect(typeof result.current.lastOkAt).toBe("number");
  });
});
