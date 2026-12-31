import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { backtestApi, pollUntilDone } from "../api/backtest";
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

describe("StrategyPage 백테스트", () => {
  it("이름을 확인하지 못한 티커는 그 사실을 표시한다", async () => {
    vi.mocked(backtestApi.run).mockResolvedValue({
      run_id: "r",
      status: "running",
      symbol: "GS",
      name: null,
    });
    vi.mocked(pollUntilDone).mockResolvedValue({
      run_id: "r",
      status: "completed",
      metrics: {
        win_rate: null,
        profit_loss_ratio: null,
        mdd: 0,
        sharpe_ratio: 0,
        total_trades: 0,
        annualized_return: 0,
      },
      trades_count: 0,
      equity_curve: [],
      unfilled_signals_count: 0,
      start_date: "2024-01-01",
      end_date: "2024-12-31",
      open_position: false,
    });
    renderPage(false);

    fireEvent.click(screen.getByRole("button", { name: "백테스트 실행" }));

    expect(await screen.findByText(/GS \(미국 티커로 조회/)).toBeInTheDocument();
  });

  it("계산할 수 없는 지표는 —로, 실제 기간과 미청산 보유는 안내로 표시한다", async () => {
    vi.mocked(backtestApi.run).mockResolvedValue({
      run_id: "r",
      status: "running",
      symbol: "005930",
      name: "삼성전자",
    });
    vi.mocked(pollUntilDone).mockResolvedValue({
      run_id: "r",
      status: "completed",
      metrics: {
        win_rate: null,
        profit_loss_ratio: null,
        mdd: 0.1,
        sharpe_ratio: 1,
        total_trades: 1,
        annualized_return: 0.2,
      },
      trades_count: 1,
      equity_curve: [],
      unfilled_signals_count: 0,
      start_date: "2024-11-01",
      end_date: "2024-12-30",
      open_position: true,
    });
    renderPage(false);

    fireEvent.change(screen.getByLabelText("종목명 또는 종목코드"), {
      target: { value: "삼성전자 " },
    });
    fireEvent.click(screen.getByRole("button", { name: "백테스트 실행" }));

    expect(await screen.findByText(/2024-11-01 ~ 2024-12-30/)).toHaveTextContent(
      "미청산",
    );
    expect(backtestApi.run).toHaveBeenCalledWith(
      expect.objectContaining({ symbol: "삼성전자" }),
    );
    expect(screen.getByText(/삼성전자\(005930\)/)).toBeInTheDocument();
    expect(screen.getByText("승률").nextSibling).toHaveTextContent("—");
    expect(screen.getByText("손익비").nextSibling).toHaveTextContent("—");
  });
});
