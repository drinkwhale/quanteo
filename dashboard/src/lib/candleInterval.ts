import type { CandleItem } from "../api/candles";

/** 차트 봉 주기 — Toss 캔들 API가 주는 1분봉·일봉 두 가지만 쓴다. */
export type ChartInterval = "1m" | "1d";

export const INTERVAL_OPTIONS: readonly {
  value: ChartInterval;
  label: string;
}[] = [
  { value: "1m", label: "1분" },
  { value: "1d", label: "일" },
];

/** 시간 오름차순 정렬 + 같은 시각 중복 제거 — 차트 라이브러리는 시각이 엄격히 증가해야 그린다. */
export function sortCandles(candles: readonly CandleItem[]): CandleItem[] {
  const byTime = new Map<number, CandleItem>();
  for (const c of candles) {
    const t = new Date(c.timestamp).getTime();
    // 해석 못 하는 시각은 차트가 거부하므로 버린다
    if (Number.isFinite(t)) byTime.set(t, c);
  }
  return [...byTime.entries()].sort((a, b) => a[0] - b[0]).map(([, c]) => c);
}
