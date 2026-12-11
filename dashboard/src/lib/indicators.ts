/**
 * 차트 보조지표 — 전부 입력 배열과 같은 길이를 돌려주고, 아직 계산할 수 없는 앞부분은 null.
 * 차트가 캔들 시각과 인덱스로 짝을 맞추기 때문에 길이를 줄이지 않는다.
 */

export interface Ohlc {
  high: number;
  low: number;
  close: number;
}

/** 단순이동평균. 창 안에 null이 하나라도 있으면 null (지표의 지표를 낼 때 앞부분 null을 건너뛴다). */
export function sma(
  values: readonly (number | null)[],
  period: number,
): (number | null)[] {
  return values.map((_, i) => {
    if (i + 1 < period) return null;
    let sum = 0;
    for (let j = i + 1 - period; j <= i; j++) {
      const v = values[j];
      if (v === null) return null;
      sum += v;
    }
    return sum / period;
  });
}

/** CCI = (TP − TP 이동평균) / (0.015 × 평균편차), TP = (고+저+종)/3. 평균편차가 0이면 0. */
export function cci(
  candles: readonly Ohlc[],
  period: number,
): (number | null)[] {
  const tp = candles.map((c) => (c.high + c.low + c.close) / 3);
  const avg = sma(tp, period);
  return tp.map((value, i) => {
    const mean = avg[i];
    if (mean === null) return null;
    let dev = 0;
    for (let j = i + 1 - period; j <= i; j++) dev += Math.abs(tp[j] - mean);
    dev /= period;
    // 같은 값의 평균도 부동소수 오차로 dev가 0이 아닌 아주 작은 수가 된다 — 상대 오차로 0 판정
    return dev <= 1e-9 * Math.abs(mean) ? 0 : (value - mean) / (0.015 * dev);
  });
}

/**
 * 스토캐스틱 (기간, %K 평활, %D 기간). raw %K = (종가 − 최저가) / (최고가 − 최저가) × 100.
 * 고가와 저가가 같아 범위가 0이면 가운데(50)로 둔다.
 */
export function stochastic(
  candles: readonly Ohlc[],
  period: number,
  smoothK: number,
  periodD: number,
): { k: (number | null)[]; d: (number | null)[] } {
  const raw = candles.map((c, i) => {
    if (i + 1 < period) return null;
    let hh = -Infinity;
    let ll = Infinity;
    for (let j = i + 1 - period; j <= i; j++) {
      hh = Math.max(hh, candles[j].high);
      ll = Math.min(ll, candles[j].low);
    }
    return hh === ll ? 50 : ((c.close - ll) / (hh - ll)) * 100;
  });
  const k = sma(raw, smoothK);
  return { k, d: sma(k, periodD) };
}
