import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  createTextWatermark,
  CrosshairMode,
  HistogramSeries,
  type IChartApi,
  type IPaneApi,
  LineSeries,
  LineStyle,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import type { CandleItem } from "../../api/candles";
import { fmtPrice } from "../../lib/format";
import { cci, sma, stochastic } from "../../lib/indicators";

interface PriceChartProps {
  /** 시간 오름차순, 시각 중복 없음 (useCandles가 보장) */
  candles: CandleItem[];
  market: "domestic" | "overseas";
  /** 분봉이면 축·마커에 시:분까지 */
  isIntraday: boolean;
  isLoading?: boolean;
  error?: Error | null;
}

/** 이동평균 기간과 색 — 토스증권 다크 차트 스크린샷에서 뽑은 색 */
const MA_LINES = [
  { period: 5, color: "#41915e" },
  { period: 20, color: "#c13538" },
  { period: 60, color: "#e57f30" },
  { period: 120, color: "#77299c" },
] as const;
const BLUE = "#4880ee";
const PURPLE = "#963cc0";
const ORANGE = "#ed762f";

/** index.css의 R G B 트리플릿 토큰을 캔버스가 읽을 수 있는 rgba() 문자열로 바꾼다. */
function token(name: string, alpha = 1): string {
  const rgb = getComputedStyle(document.documentElement)
    .getPropertyValue(`--${name}`)
    .trim()
    .split(/\s+/)
    .join(", ");
  return `rgba(${rgb}, ${alpha})`;
}

// 차트 라이브러리는 시각을 UTC로 그린다 — 로컬(한국) 시각으로 보이도록 오프셋만큼 민다.
// shortcut: 브라우저 시간대 기준이라 한국 밖(특히 서머타임 지역)에서 열면 날짜·시각이 어긋난다. 그럴 일이 생기면 Asia/Seoul 고정으로 바꿀 것
const toChartTime = (iso: string): UTCTimestamp => {
  const d = new Date(iso);
  return ((d.getTime() - d.getTimezoneOffset() * 60_000) /
    1000) as UTCTimestamp;
};

const pad = (n: number) => String(n).padStart(2, "0");
function fmtWhen(iso: string, isIntraday: boolean): string {
  const d = new Date(iso);
  const date = `${pad(d.getMonth() + 1)}.${pad(d.getDate())}`;
  return isIntraday
    ? `${date} ${pad(d.getHours())}:${pad(d.getMinutes())}`
    : `${String(d.getFullYear()).slice(2)}.${date}`;
}

function lineData(candles: CandleItem[], values: (number | null)[]) {
  return candles.flatMap((c, i) => {
    const value = values[i];
    return value === null ? [] : [{ time: toChartTime(c.timestamp), value }];
  });
}

function label(pane: IPaneApi<Time>, text: string) {
  createTextWatermark(pane, {
    horzAlign: "left",
    vertAlign: "top",
    lines: [{ text, color: token("dim"), fontSize: 12 }],
  });
}

const quiet = {
  lineWidth: 1,
  priceLineVisible: false,
  lastValueVisible: false,
  crosshairMarkerVisible: false,
} as const;

function drawChart(
  chart: IChartApi,
  candles: CandleItem[],
  market: PriceChartProps["market"],
  isIntraday: boolean,
) {
  const up = token("up");
  const down = token("down");
  const time = candles.map((c) => toChartTime(c.timestamp));
  const closes = candles.map((c) => c.close);

  // ── 가격 + 이동평균 ──
  const price = chart.addSeries(CandlestickSeries, {
    upColor: up,
    downColor: down,
    borderVisible: false,
    wickUpColor: up,
    wickDownColor: down,
    priceLineStyle: LineStyle.Dotted,
  });
  price.setData(
    candles.map((c, i) => ({
      time: time[i],
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    })),
  );
  for (const { period, color } of MA_LINES) {
    chart
      .addSeries(LineSeries, { ...quiet, color })
      .setData(lineData(candles, sma(closes, period)));
  }

  // 불러온 구간의 최고·최저가와, 거기서 지금 가격까지 몇 % 움직였는지
  const last = closes[closes.length - 1];
  const hi = candles.reduce((a, b) => (b.high > a.high ? b : a));
  const lo = candles.reduce((a, b) => (b.low < a.low ? b : a));
  const note = (p: number, c: CandleItem) => {
    const pct = ((last - p) / p) * 100;
    return `${fmtPrice(p, market)} (${pct > 0 ? "+" : ""}${pct.toFixed(2)}%, ${fmtWhen(c.timestamp, isIntraday)})`;
  };
  const markers: SeriesMarker<Time>[] = [
    {
      time: toChartTime(hi.timestamp),
      position: "aboveBar",
      shape: "arrowDown",
      color: up,
      text: note(hi.high, hi),
    },
    {
      time: toChartTime(lo.timestamp),
      position: "belowBar",
      shape: "arrowUp",
      color: down,
      text: note(lo.low, lo),
    },
  ];
  // 라이브러리는 마커가 시간순이길 요구한다
  createSeriesMarkers(
    price,
    markers.sort((a, b) => (a.time as number) - (b.time as number)),
  );

  // ── 거래량 (20) ──
  const volume = chart.addSeries(
    HistogramSeries,
    {
      priceFormat: { type: "volume" },
      priceLineVisible: false,
      lastValueVisible: true,
    },
    1,
  );
  volume.setData(
    candles.map((c, i) => ({
      time: time[i],
      value: c.volume,
      color: c.close >= c.open ? up : down,
    })),
  );
  chart.addSeries(LineSeries, { ...quiet, color: BLUE }, 1).setData(
    lineData(
      candles,
      sma(
        candles.map((c) => c.volume),
        20,
      ),
    ),
  );

  // ── CCI (14, 9): 본선 보라, 시그널 파랑, ±100 기준선 ──
  const cciLine = cci(candles, 14);
  const cciSeries = chart.addSeries(
    LineSeries,
    { ...quiet, color: PURPLE, lastValueVisible: true },
    2,
  );
  cciSeries.setData(lineData(candles, cciLine));
  chart
    .addSeries(LineSeries, { ...quiet, color: BLUE, lastValueVisible: true }, 2)
    .setData(lineData(candles, sma(cciLine, 9)));
  for (const level of [100, -100]) {
    cciSeries.createPriceLine({
      price: level,
      color: token("muted", 0.6),
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: false,
    });
  }

  // ── 스토캐스틱 (14, 1, 3): %K 파랑, %D 주황, 80/20 기준선 ──
  const stoch = stochastic(candles, 14, 1, 3);
  const kSeries = chart.addSeries(
    LineSeries,
    { ...quiet, color: BLUE, lastValueVisible: true },
    3,
  );
  kSeries.setData(lineData(candles, stoch.k));
  chart
    .addSeries(
      LineSeries,
      { ...quiet, color: ORANGE, lastValueVisible: true },
      3,
    )
    .setData(lineData(candles, stoch.d));
  for (const level of [80, 20]) {
    kSeries.createPriceLine({
      price: level,
      color: token("muted", 0.6),
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: false,
    });
  }

  const panes = chart.panes();
  [5, 1.4, 1.1, 1.1].forEach((factor, i) => panes[i]?.setStretchFactor(factor));
  label(panes[1], "거래량 (20)");
  label(panes[2], "CCI (14, 9)");
  label(panes[3], "스토캐스틱 (14, 1, 3)");
  chart.timeScale().fitContent();
}

export function PriceChart({
  candles,
  market,
  isIntraday,
  isLoading,
  error,
}: PriceChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<CandleItem | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    // autoSize: 컨테이너 크기를 ResizeObserver로 따라간다 — 수동 resize 리스너 불필요
    const chart = createChart(containerRef.current, {
      autoSize: true,
      layout: {
        background: { color: "transparent" },
        textColor: token("dim"),
        fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif",
        fontSize: 12,
        attributionLogo: false,
        panes: {
          separatorColor: token("line"),
          separatorHoverColor: token("raised"),
        },
      },
      timeScale: {
        timeVisible: isIntraday,
        secondsVisible: false,
        borderColor: token("line"),
      },
      rightPriceScale: { borderColor: token("line") },
      grid: {
        horzLines: { color: token("line", 0.5) },
        vertLines: { color: token("line", 0.5) },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: token("muted"),
          labelBackgroundColor: token("raised"),
        },
        horzLine: {
          color: token("muted"),
          labelBackgroundColor: token("raised"),
        },
      },
    });

    if (candles.length > 0) {
      drawChart(chart, candles, market, isIntraday);
      const byTime = new Map(
        candles.map((c) => [toChartTime(c.timestamp) as number, c]),
      );
      chart.subscribeCrosshairMove(({ time }) =>
        setHovered(
          time === undefined ? null : (byTime.get(time as number) ?? null),
        ),
      );
    }

    return () => chart.remove();
  }, [candles, market, isIntraday]);

  if (error) {
    return (
      <p className="state-err">차트를 불러오지 못했습니다 — {error.message}</p>
    );
  }

  // 종목·주기를 바꾸면 이전 데이터의 봉은 범례에 남기지 않는다 (effect에서 상태를 지우는 대신 렌더에서 판정)
  const shown =
    hovered && candles.includes(hovered)
      ? hovered
      : candles[candles.length - 1];

  return (
    <div className="relative h-full min-h-[560px]">
      <div
        ref={containerRef}
        className="absolute inset-0"
        role="img"
        aria-label="캔들·이동평균·거래량·CCI·스토캐스틱 차트"
      />
      {shown && (
        // 보이는 범례 — 차트 위에 떠 있지만 마우스를 가로채지 않는다
        <div className="pointer-events-none absolute left-2 top-2 z-[1] space-y-1 text-xs">
          <p className="num w-fit rounded bg-canvas/80 px-1.5 py-0.5 text-dim">
            시작{" "}
            <span className="text-ink">{fmtPrice(shown.open, market)}</span> ·
            고가 <span className="text-up">{fmtPrice(shown.high, market)}</span>{" "}
            · 저가{" "}
            <span className="text-down">{fmtPrice(shown.low, market)}</span> ·
            종가{" "}
            <span className="text-ink">{fmtPrice(shown.close, market)}</span>
          </p>
          <p className="w-fit rounded bg-canvas/80 px-1.5 py-0.5 text-dim">
            이동평균선{" "}
            {MA_LINES.map(({ period, color }) => (
              <span key={period} className="num ml-1" style={{ color }}>
                {period}
              </span>
            ))}
          </p>
        </div>
      )}
      {isLoading && (
        <p className="absolute inset-x-0 top-3 text-center text-xs text-muted">
          캔들 불러오는 중…
        </p>
      )}
      {!isLoading && candles.length === 0 && (
        <p className="absolute inset-0 flex items-center justify-center text-xs text-muted">
          이 기간에 캔들 데이터가 없습니다.
        </p>
      )}
    </div>
  );
}
