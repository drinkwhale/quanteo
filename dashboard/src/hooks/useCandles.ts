import { useEffect, useState } from "react";
import { CandleItem, getCandles } from "../api/candles";
import { sortCandles, type ChartInterval } from "../lib/candleInterval";

interface UseCandlesOptions {
  interval?: ChartInterval;
}

/** API 한 번에 받을 수 있는 최대 봉 수 — 120일 이동평균을 그리려면 최소 120봉이 필요하다 */
const PAGE_SIZE = 200;

// 결과가 없을 때 매번 새 []를 돌려주면 [candles]에 의존하는 차트가 렌더마다 다시 만들어진다
const NO_CANDLES: CandleItem[] = [];

interface CandleResult {
  key: string;
  candles: CandleItem[];
  error: Error | null;
}

/**
 * 응답에 "어느 요청의 결과인지"(key)를 같이 들고 있다가, 현재 요청과 key가 다르면 버린다.
 * 종목을 빠르게 바꿨을 때 늦게 도착한 이전 종목 캔들이 새 종목 제목 아래 그려지는 것을 막는다.
 */
export function useCandles(
  symbol: string | null,
  options: UseCandlesOptions = {},
) {
  const { interval = "1d" } = options;
  const key = symbol ? `${symbol}|${interval}` : null;
  const [result, setResult] = useState<CandleResult | null>(null);

  useEffect(() => {
    if (!symbol || !key) return;
    let alive = true;

    getCandles(symbol, interval, PAGE_SIZE)
      .then((response) => {
        if (alive) {
          setResult({ key, candles: sortCandles(response.items), error: null });
        }
      })
      .catch((err: unknown) => {
        if (!alive) return;
        setResult({
          key,
          candles: NO_CANDLES,
          error: err instanceof Error ? err : new Error("알 수 없는 오류"),
        });
      });

    return () => {
      alive = false;
    };
  }, [symbol, key, interval]);

  const current = result?.key === key ? result : null;

  return {
    candles: current?.candles ?? NO_CANDLES,
    isLoading: key !== null && current === null,
    error: current?.error ?? null,
  };
}
