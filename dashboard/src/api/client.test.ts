import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./client";

describe("request 타임아웃", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("응답이 오지 않으면 10초 뒤 요청 시간 초과 에러로 reject한다", async () => {
    // abort되면 reject하고, 아니면 영원히 매달리는 fetch
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener("abort", () =>
              reject(init.signal?.reason ?? new Error("aborted")),
            );
          }),
      ),
    );

    const pending = api.getStatus();
    const assertion = expect(pending).rejects.toThrow("요청 시간 초과 (10초)");
    await vi.advanceTimersByTimeAsync(10_000);
    await assertion;
  });

  it("변경 요청(POST)의 타임아웃은 처리됐을 수 있다고 알린다", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener("abort", () =>
              reject(init.signal?.reason ?? new Error("aborted")),
            );
          }),
      ),
    );

    const pending = api.kill();
    const assertion = expect(pending).rejects.toThrow(
      "응답 없음 (10초) — 처리됐을 수 있으니 목록·상태를 확인하세요",
    );
    await vi.advanceTimersByTimeAsync(10_000);
    await assertion;
  });
});
