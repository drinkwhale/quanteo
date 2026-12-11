import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { BotStatus } from "../api/types";
import { StrategyPage } from "./Strategy";

vi.mock("../api/backtest", () => ({
  backtestApi: { run: vi.fn(), status: vi.fn() },
  pollUntilDone: vi.fn(),
}));

const PAUSED: BotStatus = {
  running: true,
  halt_level: "pause",
  env: "vps",
  market: "domestic",
  uptime_seconds: 60,
  started_at: null,
};

function renderPage(isStale: boolean) {
  return render(
    <StrategyPage
      status={PAUSED}
      isStale={isStale}
      risk={null}
      logs={[]}
      connected
      stockNames={new Map()}
    />,
  );
}

describe("StrategyPage 운용 상태", () => {
  it("최신 상태면 해당 단계를 '현재 단계'로 표시한다", () => {
    renderPage(false);

    expect(screen.getByText("현재 단계")).toBeInTheDocument();
    expect(screen.queryByText("마지막 확인 값")).toBeNull();
    expect(document.querySelectorAll('[aria-current="step"]')).toHaveLength(1);
  });

  it("stale이면 '마지막 확인 값'으로 바꾸고 현재 단계를 단정하지 않는다", () => {
    renderPage(true);

    expect(screen.getByText("마지막 확인 값")).toBeInTheDocument();
    expect(screen.queryByText("현재 단계")).toBeNull();
    expect(document.querySelectorAll('[aria-current="step"]')).toHaveLength(0);
  });
});
