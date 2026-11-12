import { describe, expect, it } from "vitest";
import type { LogEntry } from "../hooks/useStream";
import { parseCci, parseReliability } from "./signals";

function log(event_type: string, payload: unknown): LogEntry {
  return { event_type, payload, timestamp: "", source: "", _key: 0 };
}

describe("parseCci", () => {
  it("정상 payload는 타임프레임별로 파싱한다", () => {
    const result = parseCci([
      log("cci_snapshot", {
        "5m": { value: 120.5, signal: "buy", cross: "golden" },
        "1d": { value: -30, signal: "sell", cross: null },
      }),
    ]);

    expect(result?.[0]).toMatchObject({
      key: "5m",
      value: 120.5,
      signal: "buy",
      cross: "golden",
    });
    expect(result?.[3]).toMatchObject({
      key: "1d",
      value: -30,
      signal: "sell",
    });
    // 누락된 타임프레임은 빈 값
    expect(result?.[1]).toMatchObject({ value: null, signal: "neutral" });
  });

  it.each([
    ["스냅샷 없음", []],
    ["null", [log("cci_snapshot", null)]],
    ["문자열", [log("cci_snapshot", "oops")]],
    ["빈 객체", [log("cci_snapshot", {})]],
    [
      "모든 프레임의 필드 타입이 틀림",
      [
        log("cci_snapshot", {
          "5m": { value: "abc", signal: 3, cross: 1 },
          "1d": { value: null, signal: "buy" },
        }),
      ],
    ],
  ])("%s이면 null이다", (_name, logs) => {
    expect(parseCci(logs)).toBeNull();
  });

  it("유효한 프레임과 필드 타입이 틀린 프레임이 섞이면 틀린 프레임은 값 없음으로 둔다", () => {
    const result = parseCci([
      log("cci_snapshot", {
        "5m": { value: 10, signal: "buy", cross: null },
        "15m": { value: "abc", signal: 3, cross: 1 },
      }),
    ]);
    expect(result?.[0]).toMatchObject({ value: 10, signal: "buy" });
    // "중립" 같은 신호를 지어내지 않는다 — 화면은 value가 null이면 "—"/"대기"로 그린다
    expect(result?.[1]).toMatchObject({ value: null, cross: null });
  });
});

describe("parseReliability", () => {
  it("정상 payload는 파싱한다", () => {
    expect(
      parseReliability([
        log("reliability_score", { score: 5, breakdown: { daily_gc: 2 } }),
      ]),
    ).toEqual({ score: 5, breakdown: { daily_gc: 2 } });
  });

  it("breakdown이 없으면 빈 객체로 파싱한다", () => {
    expect(parseReliability([log("reliability_score", { score: -2 })])).toEqual(
      { score: -2, breakdown: {} },
    );
  });

  it.each([
    ["빈 객체", {}],
    ["null", null],
    ["문자열", "x"],
    ["score가 문자열", { score: "5" }],
    ["score가 NaN", { score: NaN }],
    ["breakdown이 배열", { score: 1, breakdown: [1] }],
  ])("%s이면 null이다", (_name, payload) => {
    expect(parseReliability([log("reliability_score", payload)])).toBeNull();
  });
});
