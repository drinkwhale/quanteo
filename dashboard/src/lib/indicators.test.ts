import { describe, expect, it } from "vitest";
import type { CandleItem } from "../api/candles";
import { sortCandles } from "./candleInterval";
import { cci, sma, stochastic } from "./indicators";

describe("sma", () => {
  it("창이 차기 전과 창 안에 null이 있으면 null", () => {
    expect(sma([1, 2, 3, 4], 2)).toEqual([null, 1.5, 2.5, 3.5]);
    expect(sma([null, 2, 4, 6], 2)).toEqual([null, null, 3, 5]);
  });
});

describe("cci", () => {
  it("TP 평균에서 평균편차의 몇 배 떨어졌는지를 0.015로 나눠 낸다", () => {
    const flat = (close: number) => ({ high: close, low: close, close });
    // TP = 1,2,3 → 평균 2, 평균편차 2/3 → 마지막 (3-2)/(0.015*2/3) = 100
    const out = cci([flat(1), flat(2), flat(3)], 3);
    expect(out[0]).toBeNull();
    expect(out[2]).toBeCloseTo(100, 6);
  });

  it("값이 전부 같으면 0으로 나누지 않고 0", () => {
    const same = { high: 5, low: 5, close: 5 };
    expect(cci([same, same], 2)).toEqual([null, 0]);
  });

  it("딱 떨어지지 않는 같은 값이 이어져도 부동소수 오차로 값이 튀지 않고 0", () => {
    const flat = { high: 99.9, low: 99.9, close: 99.9 };
    expect(cci(Array(14).fill(flat), 14)[13]).toBe(0);
  });
});

describe("stochastic", () => {
  it("기간 내 최저~최고 사이에서 종가 위치(%)와 그 이동평균(%D)", () => {
    const bars = [
      { high: 10, low: 0, close: 5 },
      { high: 10, low: 0, close: 10 },
      { high: 10, low: 0, close: 0 },
    ];
    const { k, d } = stochastic(bars, 2, 1, 2);
    expect(k).toEqual([null, 100, 0]);
    expect(d).toEqual([null, null, 50]);
  });

  it("범위가 0이면 50", () => {
    const same = { high: 5, low: 5, close: 5 };
    expect(stochastic([same], 1, 1, 1).k).toEqual([50]);
  });
});

describe("sortCandles", () => {
  const bar = (
    iso: string,
    o: number,
    h: number,
    l: number,
    c: number,
  ): CandleItem => ({
    timestamp: iso,
    open: o,
    high: h,
    low: l,
    close: c,
    volume: 10,
  });

  it("같은 시각 봉은 하나로 합치고 오름차순으로 둔다", () => {
    const a = bar("2026-12-11T00:01:00Z", 1, 1, 1, 1);
    const b = bar("2026-12-11T00:00:00Z", 2, 2, 2, 2);
    expect(sortCandles([a, b, a])).toEqual([b, a]);
  });
});
