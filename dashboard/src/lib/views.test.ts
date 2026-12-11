import { describe, expect, it } from "vitest";
import { chartHref, parseHash } from "./views";

describe("parseHash", () => {
  it("#chart/종목은 차트 화면과 그 종목으로 읽는다", () => {
    expect(parseHash(chartHref("005930"))).toEqual({
      view: "chart",
      symbol: "005930",
    });
  });

  it("종목 없는 차트·다른 화면·모르는 해시", () => {
    expect(parseHash("#chart")).toEqual({ view: "chart", symbol: null });
    expect(parseHash("#bot/005930")).toEqual({ view: "bot", symbol: null });
    expect(parseHash("#nope")).toEqual({ view: "desk", symbol: null });
    expect(parseHash("")).toEqual({ view: "desk", symbol: null });
    // 잘못 인코딩된 종목은 예외 대신 종목 없음으로
    expect(parseHash("#chart/%E0%A4")).toEqual({ view: "chart", symbol: null });
  });
});
