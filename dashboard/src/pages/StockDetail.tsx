import { useState } from "react";
import { Panel } from "../components/Panel";
import { Segmented } from "../components/Segmented";
import { PriceChart } from "../components/chart/PriceChart";
import { SymbolQuickPick } from "../components/chart/SymbolQuickPick";
import { useCandles } from "../hooks/useCandles";
import { useStockNames } from "../hooks/useStockNames";
import { INTERVAL_OPTIONS, type ChartInterval } from "../lib/candleInterval";
import { chartHref } from "../lib/views";

interface StockDetailProps {
  /** URL(#chart/005930)로 지정된 종목 — 운용 화면에서 종목을 누르면 여기로 들어온다 */
  symbol: string | null;
  /** 보유·최근 거래 종목 (App이 포지션·주문·체결에서 모은 목록) */
  recentSymbols: string[];
  stockNames: Map<string, string>;
}

// 국내 종목코드는 6자리 숫자 — 그 밖(AAPL 등)은 해외로 보고 달러로 표기한다
const marketOf = (symbol: string) =>
  /^\d{6}$/.test(symbol) ? "domestic" : "overseas";

export function StockDetail({
  symbol,
  recentSymbols,
  stockNames,
}: StockDetailProps) {
  const [interval, setInterval] = useState<ChartInterval>("1d");

  // URL에 종목이 없으면 첫 보유 종목을 띄워, 화면에 들어오자마자 차트가 보이게 한다.
  // 포지션·주문·체결 폴링이 따로 도착하며 목록 순서가 바뀌어도 차트가 저절로
  // 다른 종목으로 넘어가지 않도록, 자동 선택은 처음 한 번만 한다.
  const [autoPicked, setAutoPicked] = useState<string | null>(null);
  if (autoPicked === null && recentSymbols.length > 0) {
    setAutoPicked(recentSymbols[0]);
  }
  const selected = symbol ?? autoPicked;

  const { candles, isLoading, error } = useCandles(selected, { interval });

  // 운용 화면 표나 코드로 직접 연 종목은 App의 이름 캐시에 없을 수 있어 따로 조회한다
  const pickedNames = useStockNames(symbol ? [symbol] : []);
  const displayName = selected
    ? (stockNames.get(selected) ?? pickedNames.get(selected) ?? selected)
    : null;

  return (
    <div className="grid grid-cols-1 gap-3 lg:h-full lg:grid-cols-[260px_minmax(0,1fr)]">
      <Panel title="종목" meta={`${recentSymbols.length}개`}>
        <SymbolQuickPick
          symbols={recentSymbols}
          names={stockNames}
          selected={selected}
          // 선택도 URL로 — 뒤로가기로 이전 종목에 돌아갈 수 있다
          onSymbolSelect={(next) => {
            window.location.hash = chartHref(next);
          }}
        />
      </Panel>

      <Panel
        title={displayName ?? "차트"}
        meta={displayName && displayName !== selected ? selected : undefined}
        className="min-h-[640px]"
        bodyClassName="overflow-hidden p-2"
        actions={
          <Segmented
            label="봉 주기"
            options={INTERVAL_OPTIONS}
            value={interval}
            onChange={setInterval}
          />
        }
      >
        {selected ? (
          <PriceChart
            candles={candles}
            market={marketOf(selected)}
            isIntraday={interval === "1m"}
            isLoading={isLoading}
            error={error}
          />
        ) : (
          <p className="state-msg">
            왼쪽에서 종목을 고르거나 종목코드(예: 005930, AAPL)로 조회하면 캔들
            차트가 표시됩니다.
          </p>
        )}
      </Panel>
    </div>
  );
}
