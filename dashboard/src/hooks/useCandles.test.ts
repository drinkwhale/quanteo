import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getCandles, type CandleItem, type CandleList } from "../api/candles";
import { useCandles } from "./useCandles";

vi.mock("../api/candles", () => ({ getCandles: vi.fn() }));

const candle = (close: number): CandleItem => ({
  timestamp: "2026-01-01",
  open: close,
  high: close,
  low: close,
  close,
  volume: 1,
});

function deferred() {
  let resolve!: (v: CandleList) => void;
  const promise = new Promise<CandleList>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

describe("useCandles", () => {
  beforeEach(() => {
    vi.mocked(getCandles).mockReset();
  });

  it("로딩 중 여러 번 렌더해도 candles 참조가 같다", () => {
    vi.mocked(getCandles).mockReturnValue(new Promise(() => {}));
    const { result, rerender } = renderHook(() => useCandles("005930"));
    const first = result.current.candles;
    rerender();
    rerender();

    expect(result.current.isLoading).toBe(true);
    expect(result.current.candles).toBe(first);
  });

  it("종목을 바꾼 뒤 늦게 도착한 이전 종목 응답은 버린다", async () => {
    const a = deferred();
    const b = deferred();
    vi.mocked(getCandles)
      .mockReturnValueOnce(a.promise)
      .mockReturnValueOnce(b.promise);

    const { result, rerender } = renderHook(
      ({ symbol }) => useCandles(symbol),
      { initialProps: { symbol: "005930" } },
    );
    rerender({ symbol: "000660" });

    await act(async () => {
      b.resolve({ items: [candle(2)] });
    });
    await act(async () => {
      a.resolve({ items: [candle(1)] });
    });

    expect(result.current.candles).toEqual([candle(2)]);
  });

  it("일봉은 120일 이동평균이 그려지도록 최대치(200봉)를 받는다", () => {
    vi.mocked(getCandles).mockReturnValue(new Promise(() => {}));
    renderHook(() => useCandles("005930"));
    expect(getCandles).toHaveBeenCalledWith("005930", "1d", 200);
  });

  it("최신순으로 와도 차트가 그릴 수 있게 시간 오름차순으로 돌려준다", async () => {
    const at = (iso: string, close: number) => ({ ...candle(close), timestamp: iso });
    vi.mocked(getCandles).mockResolvedValue({
      items: [at("2026-12-11", 3), at("2026-12-10", 2), at("2026-12-09", 1)],
    });
    const { result } = renderHook(() => useCandles("005930"));
    await act(async () => {});
    expect(result.current.candles.map((c) => c.close)).toEqual([1, 2, 3]);
  });
});
