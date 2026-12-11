import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { LogEntry } from "../hooks/useStream";
import { StreamLog } from "./StreamLog";

describe("StreamLog", () => {
  it("소문자 side의 order_submitted payload를 읽을 수 있는 한 줄로 보여준다", () => {
    const logs: LogEntry[] = [
      {
        event_type: "order_submitted",
        payload: { side: "buy", symbol: "005930", price: 70000 },
        timestamp: "2026-01-01T09:00:00",
        source: "executor",
        _key: 1,
      },
    ];
    render(<StreamLog logs={logs} connected stockNames={new Map()} />);

    const side = screen.getByText("매수");
    expect(side).toHaveClass("text-up");
    expect(screen.queryByText(/"side"/)).not.toBeInTheDocument();
  });
});
