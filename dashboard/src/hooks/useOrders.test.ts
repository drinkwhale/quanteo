import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { useOrders } from "./useOrders";

vi.mock("../api/client", () => ({ api: { getOrders: vi.fn() } }));

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useOrders", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.mocked(api.getOrders).mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("조회가 실패하면 error를 세팅하고, 다음 폴링이 성공하면 error=null로 돌아온다", async () => {
    vi.mocked(api.getOrders).mockRejectedValueOnce(new Error("500 down"));
    const { result } = renderHook(() => useOrders(1000));
    await tick(0);
    expect(result.current.error).toBe("500 down");

    vi.mocked(api.getOrders).mockResolvedValue({ items: [], total: 0 });
    await tick(1000);

    expect(result.current.error).toBeNull();
  });
});
