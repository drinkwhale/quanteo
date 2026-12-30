import { RotateCw } from "lucide-react";
import { Panel } from "../components/Panel";
import { useWatchlist } from "../hooks/useWatchlist";
import { fmtStamp } from "../lib/format";
import { chartHref } from "../lib/views";

// Stock Miner가 박병창 매수 3원칙 충족 시에만 score_snapshot에 넣는 키 (daily_job.py).
const BBC_KEY = "bbc_principle";

/**
 * score_snapshot은 등록 시점 스코어 축 구성이 고정돼 있지 않아(analyst_agent의
 * score_breakdown 축이 바뀔 수 있음) 특정 키를 하드코딩하지 않고 있는 그대로
 * 나열한다.
 */
function ScoreSnapshot({ snapshot }: { snapshot: Record<string, number> }) {
  const entries = Object.entries(snapshot).filter(([key]) => key !== BBC_KEY);
  if (entries.length === 0) return <span className="text-muted">—</span>;
  return (
    <span className="text-xs text-dim">
      {entries.map(([key, value]) => `${key} ${value}`).join(" · ")}
    </span>
  );
}

function BbcBadge({ principle }: { principle: number }) {
  return (
    <span
      title="박병창 매수 원칙 충족 — 가장 최근 Stock Miner 실행일 기준"
      className="ml-2 inline-flex h-5 items-center whitespace-nowrap rounded-full bg-primary/10 px-2 text-2xs font-bold text-primary"
    >
      BBC {principle}원칙
    </span>
  );
}

function SellBadge({ date }: { date: string }) {
  return (
    <span
      title={`${date} 매도 2원칙 발생 — 3거래일 뒤 목록에서 삭제됩니다`}
      className="ml-2 inline-flex h-5 items-center whitespace-nowrap rounded-full bg-muted/10 px-2 text-2xs font-bold text-dim"
    >
      매도 2원칙 {date.slice(5).replace("-", ".")}
    </span>
  );
}

export function WatchlistPage() {
  const { watchlist, error, isLoading, refetch } = useWatchlist();
  // BBC 충족 종목을 위로 — sort는 안정 정렬이라 나머지는 API 순서(등록일순)를 유지한다.
  const items = [...(watchlist?.items ?? [])].sort(
    (a, b) =>
      Number(BBC_KEY in b.score_snapshot) - Number(BBC_KEY in a.score_snapshot),
  );

  return (
    <Panel
      title="관심종목"
      meta={watchlist ? `${items.length}건` : undefined}
      className="lg:h-full"
      actions={
        <button
          type="button"
          onClick={refetch}
          className="btn btn-icon h-7 w-7"
          title="새로고침"
          aria-label="관심종목 새로고침"
        >
          <RotateCw aria-hidden="true" className="h-3.5 w-3.5" />
        </button>
      }
    >
      {error && <p className="state-err">{error}</p>}

      {isLoading && <p className="state-msg">관심종목 불러오는 중…</p>}

      {!isLoading && !error && items.length === 0 && (
        <p className="state-msg">
          아직 등록된 관심종목이 없습니다.
          <br />
          Stock Miner가 평일 18:30 추천 상위 종목을 자동으로 등록하고,
          <br />
          7일간 다시 추천되지 않거나 매도 2원칙 발생 후 3거래일이 지난 종목은
          <br />
          자동으로 제외합니다.
        </p>
      )}

      {!isLoading && items.length > 0 && (
        <table className="tbl">
          <thead>
            <tr>
              <th scope="col">종목</th>
              <th scope="col">최근 추천</th>
              <th scope="col">출처</th>
              <th scope="col">등록 시점 스코어</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.symbol}>
                <td>
                  <a
                    href={chartHref(item.symbol)}
                    className="stock-link inline-block"
                  >
                    {item.name}
                  </a>
                  <span className="ml-2 font-mono text-2xs text-muted">
                    {item.symbol}
                  </span>
                  {BBC_KEY in item.score_snapshot && (
                    <BbcBadge principle={item.score_snapshot[BBC_KEY]} />
                  )}
                  {item.sell_signal_date && (
                    <SellBadge date={item.sell_signal_date} />
                  )}
                </td>
                <td className="font-mono text-xs text-muted">
                  {fmtStamp(item.added_at)}
                </td>
                <td className="text-dim">{item.source}</td>
                <td>
                  <ScoreSnapshot snapshot={item.score_snapshot} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
