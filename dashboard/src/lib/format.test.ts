import { describe, expect, it } from "vitest";
import {
  fmtClock,
  fmtIndexChange,
  fmtIndexPrice,
  fmtPnl,
  fmtPrice,
  fmtStamp,
  fmtUptime,
  marketOf,
  SIDE_LABEL,
  sideClass,
  toNumber,
  trendClass,
} from "./format";

describe("toNumber", () => {
  it.each<[string, unknown, number]>([
    ["숫자", 12.5, 12.5],
    ["숫자 문자열", "2895.0", 2895],
    ["null", null, 0],
    ["undefined", undefined, 0],
    ["빈 문자열", "", 0],
    ["숫자가 아닌 문자열", "abc", 0],
    ["NaN", Number.NaN, 0],
  ])("%s → %s", (_name, input, expected) => {
    expect(toNumber(input as number | string)).toBe(expected);
  });
});

describe("fmtPrice", () => {
  it.each<[number | string, string, string]>([
    [70000, "domestic", "70,000원"],
    [1234567.6, "domestic", "1,234,568원"],
    ["241605.412", "domestic", "241,605원"],
    [-0.4, "domestic", "0원"],
    [-1500, "domestic", "-1,500원"],
    [12.3, "overseas", "$12.30"],
    [1234.5, "overseas", "$1,234.50"],
    [-12.3, "overseas", "-$12.30"],
    [-0.001, "overseas", "$0.00"],
    [-0.004, "overseas", "$0.00"],
  ])("%s (%s) → %s", (n, market, expected) => {
    expect(fmtPrice(n, market)).toBe(expected);
  });
});

describe("fmtPnl", () => {
  it.each<[number, number, string, string]>([
    [1000, 0.0512, "domestic", "+1,000원 (5.12%)"],
    [-6566989, -0.1018, "domestic", "-6,566,989원 (10.18%)"],
    [0, 0, "domestic", "0원 (0.00%)"],
    [12.3, 0.01, "overseas", "+$12.30 (1.00%)"],
  ])("%s / %s (%s) → %s", (amount, rate, market, expected) => {
    expect(fmtPnl(amount, rate, market)).toBe(expected);
  });
});

describe("trendClass", () => {
  it.each<[number | string, string]>([
    [1, "text-up"],
    ["2.5", "text-up"],
    [-1, "text-down"],
    [0, "text-muted"],
  ])("%s → %s", (value, expected) => {
    expect(trendClass(value)).toBe(expected);
  });
});

describe("sideClass / SIDE_LABEL", () => {
  it.each<["BUY" | "SELL" | null, string]>([
    ["BUY", "text-up"],
    ["SELL", "text-down"],
    [null, "text-muted"],
  ])("sideClass(%s) → %s", (side, expected) => {
    expect(sideClass(side)).toBe(expected);
  });

  it("SIDE_LABEL은 매수/매도다", () => {
    expect(SIDE_LABEL).toEqual({ BUY: "매수", SELL: "매도" });
  });
});

describe("marketOf", () => {
  it.each<[string, string]>([
    ["005930", "domestic"],
    ["AAPL", "overseas"],
    ["TSLA", "overseas"],
  ])("%s → %s", (symbol, expected) => {
    expect(marketOf(symbol)).toBe(expected);
  });
});

// 로컬 시각 생성자로 만들어 실행 환경의 타임존에 흔들리지 않는다
describe("fmtClock / fmtStamp", () => {
  const at = new Date(2026, 0, 2, 9, 5, 3);

  it("fmtClock은 시·분·초를 두 자리로 채운다", () => {
    expect(fmtClock(at)).toBe("09:05:03");
  });

  it("fmtStamp는 월.일 시각을 두 자리로 채운다", () => {
    // 오프셋 없는 ISO 문자열은 로컬 시각으로 해석된다
    expect(fmtStamp("2026-01-02T09:05:03")).toBe("01.02 09:05:03");
  });

  it("파싱할 수 없는 입력은 원본 문자열을 돌려준다", () => {
    expect(fmtClock("not-a-date")).toBe("not-a-date");
    expect(fmtStamp("not-a-date")).toBe("not-a-date");
  });
});

describe("fmtUptime", () => {
  it.each<[number, string]>([
    [48, "48초"],
    [3 * 3600 + 12 * 60, "3시간 12분"],
    [54 * 86400 + 22 * 3600, "54일 22시간"],
  ])("%s초 → %s", (seconds, expected) => {
    expect(fmtUptime(seconds)).toBe(expected);
  });
});

describe("fmtIndexPrice / fmtIndexChange", () => {
  it("지수는 통화 기호 없이 소수점 2자리다", () => {
    expect(fmtIndexPrice(2612.5)).toBe("2,612.50");
  });

  it.each<[number, number, string]>([
    [12.34, 0.0045, "+12.34 (0.45%)"],
    [-37.01, -0.0045, "-37.01 (0.45%)"],
  ])("%s / %s → %s", (change, rate, expected) => {
    expect(fmtIndexChange(change, rate)).toBe(expected);
  });
});
