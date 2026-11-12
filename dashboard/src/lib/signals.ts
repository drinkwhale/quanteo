import type { LogEntry } from "../hooks/useStream";

export interface CciTimeframe {
  key: string;
  label: string;
  value: number | null;
  signal: "buy" | "sell" | "neutral";
  cross: "golden" | "dead" | null;
}

export const CCI_FRAMES = [
  { key: "5m", label: "5분" },
  { key: "15m", label: "15분" },
  { key: "1h", label: "1시간" },
  { key: "1d", label: "일봉" },
] as const;

/** 항목별 가감점 — 백엔드 ReliabilityScore.breakdown은 dict[str, int](감점은 음수). */
export interface Reliability {
  score: number;
  breakdown: Record<string, number>;
}

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

const isNum = (v: unknown): v is number =>
  typeof v === "number" && Number.isFinite(v);

const SIGNALS = ["buy", "sell", "neutral"] as const;

/** 필드 타입이 하나라도 틀리면 null — 읽을 수 없는 값을 신호로 지어내지 않는다. */
function parseFrame(raw: unknown): Omit<CciTimeframe, "key" | "label"> | null {
  if (!isRecord(raw) || !isNum(raw.value)) return null;
  const signal = SIGNALS.find((s) => s === raw.signal);
  const cross = raw.cross ?? null;
  if (!signal || (cross !== null && cross !== "golden" && cross !== "dead")) {
    return null;
  }
  return { value: raw.value, signal, cross };
}

/**
 * 스트림 payload는 외부 입력 — 유효한 프레임이 하나도 없으면 null(화면은 "수신 전" 상태).
 * 일부만 유효하면 나머지 프레임은 value=null(화면에서 "—"/"대기")로 둔다.
 */
export function parseCci(logs: LogEntry[]): CciTimeframe[] | null {
  const p = logs.find((l) => l.event_type === "cci_snapshot")?.payload;
  if (!isRecord(p)) return null;
  const parsed = CCI_FRAMES.map(({ key, label }) => ({
    key,
    label,
    frame: parseFrame(p[key]),
  }));
  if (parsed.every((f) => f.frame === null)) return null;
  return parsed.map(({ key, label, frame }) => ({
    key,
    label,
    ...(frame ?? { value: null, signal: "neutral" as const, cross: null }),
  }));
}

export function parseReliability(logs: LogEntry[]): Reliability | null {
  const p = logs.find((l) => l.event_type === "reliability_score")?.payload;
  if (!isRecord(p) || !isNum(p.score)) return null;
  const raw = p.breakdown ?? {};
  if (!isRecord(raw)) return null;
  const breakdown = Object.fromEntries(
    Object.entries(raw).filter((e): e is [string, number] => isNum(e[1])),
  );
  return { score: p.score, breakdown };
}
