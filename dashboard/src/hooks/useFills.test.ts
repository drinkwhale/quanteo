import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { useFills } from "./useFills";

vi.mock("../api/client", () => ({ api: { getFills: vi.fn() } }));

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useFills", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.mocked(api.getFills).mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("503도 error로 올린다 — 브로커가 끊긴 걸 '체결 내역 없음'으로 보이게 하지 않는다", async () => {
    vi.mocked(api.getFills).mockRejectedValue(
      new Error("503 Service Unavailable: broker down"),
    );
    const { result } = renderHook(() => useFills(1000));
    await tick(0);

    expect(result.current.error).toBe("503 Service Unavailable: broker down");
  });

  it("실패 뒤 폴링이 성공하면 error=null로 돌아온다", async () => {
    vi.mocked(api.getFills).mockRejectedValueOnce(new Error("500 down"));
    const { result } = renderHook(() => useFills(1000));
    await tick(0);
    expect(result.current.error).toBe("500 down");

    vi.mocked(api.getFills).mockResolvedValue({ items: [], total: 0 });
    await tick(1000);

    expect(result.current.error).toBeNull();
  });
});
