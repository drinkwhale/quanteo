import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LogEntry } from "../hooks/useStream";
import { SignalToaster } from "./SignalToaster";

const NAMES = new Map([["005930", "삼성전자"]]);

function log(key: number, event_type: string, payload: unknown): LogEntry {
  return {
    _key: key,
    event_type,
    payload,
    timestamp: "2026-11-12T09:00:00+09:00",
    source: "test",
  };
}

const signal = (key: number, symbol = "005930") =>
  log(key, "signal", { symbol, side: "BUY", price: 70000, reason: `r${key}` });

describe("SignalToaster", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("signal 이벤트를 토스트로 띄운다", () => {
    render(<SignalToaster logs={[signal(1)]} stockNames={NAMES} />);

    expect(screen.getByText("매수 시그널")).toHaveClass("text-up");
    expect(screen.getByText("삼성전자 @ 70,000원")).toBeInTheDocument();
    expect(screen.getByText("r1")).toBeInTheDocument();
  });

  it("signal이 아니거나 모양이 틀린 payload는 무시한다", () => {
    render(
      <SignalToaster
        logs={[
          log(1, "order", { symbol: "005930", side: "BUY" }),
          log(2, "signal", null),
          log(3, "signal", { side: "BUY" }),
          log(4, "signal", { symbol: "005930", side: "HOLD" }),
        ]}
        stockNames={NAMES}
      />,
    );

    expect(screen.queryByText(/시그널/)).toBeNull();
  });

  it("8초 뒤 사라진다", () => {
    render(<SignalToaster logs={[signal(1)]} stockNames={NAMES} />);
    expect(screen.getByText("매수 시그널")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(7_999);
    });
    expect(screen.getByText("매수 시그널")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(screen.queryByText("매수 시그널")).toBeNull();
  });

  it("동시에 5개까지만 뜬다", () => {
    const logs = [7, 6, 5, 4, 3, 2, 1].map((k) => signal(k));
    render(<SignalToaster logs={logs} stockNames={NAMES} />);

    expect(screen.getAllByText("매수 시그널")).toHaveLength(5);
  });
});
