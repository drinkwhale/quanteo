import { afterEach, expect, it, vi } from "vitest";
import { pollUntilDone } from "./backtest";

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
