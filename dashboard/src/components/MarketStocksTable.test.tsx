import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MarketStocksTable } from "./MarketStocksTable";

describe("MarketStocksTable", () => {
  it("조회가 실패하면 에러만 보이고 '데이터가 없습니다'는 띄우지 않는다", () => {
    render(
      <MarketStocksTable
        stocks={[]}
        sortBy="trading_value"
        onSortChange={() => {}}
        error="HTTP 500"
        stockNames={new Map()}
      />,
    );

    expect(screen.getByText(/주도주 조회 실패 — HTTP 500/)).toBeInTheDocument();
    expect(screen.queryByText(/수집된 시장 데이터가 없습니다/)).toBeNull();
  });
});
