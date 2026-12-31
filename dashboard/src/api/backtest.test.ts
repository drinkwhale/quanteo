import { afterEach, expect, it, vi } from "vitest";
import { backtestApi, pollUntilDone } from "./backtest";

afterEach(() => vi.unstubAllGlobals());

it("실패한 백테스트는 서버가 준 사유를 그대로 알린다", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          run_id: "r",
          status: "failed",
          created_at: "",
          error_msg: "일봉이 부족합니다.",
        }),
      ),
    ),
  );

  await expect(pollUntilDone("r", () => {})).rejects.toThrow(
    /^일봉이 부족합니다\.$/,
  );
});

it("거절된 요청은 서버의 안내 문장만 알린다", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "종목을 찾을 수 없습니다." }), {
        status: 400,
      }),
    ),
  );

  await expect(backtestApi.run({ symbol: "x" })).rejects.toThrow(
    /^종목을 찾을 수 없습니다\.$/,
  );
});
