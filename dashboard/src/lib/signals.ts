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

function parseFrame(key: string, label: string, raw: unknown): CciTimeframe {
  const d = isRecord(raw) ? raw : {};
  return {
    key,
    label,
    value: isNum(d.value) ? d.value : null,
    signal: d.signal === "buy" || d.signal === "sell" ? d.signal : "neutral",
    cross: d.cross === "golden" || d.cross === "dead" ? d.cross : null,
  };
}

/** 스트림 payload는 외부 입력 — 모양이 맞지 않으면 null(화면은 "수신 전" 상태). */
export function parseCci(logs: LogEntry[]): CciTimeframe[] | null {
  const p = logs.find((l) => l.event_type === "cci_snapshot")?.payload;
  if (!isRecord(p)) return null;
  return CCI_FRAMES.map(({ key, label }) => parseFrame(key, label, p[key]));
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
