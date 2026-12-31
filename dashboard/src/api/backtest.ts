// 백테스트 Control API 클라이언트
import { fetchWithTimeout } from "./client";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetchWithTimeout(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    let detail: unknown;
    try {
      detail = JSON.parse(text).detail;
    } catch {
      // JSON이 아니면 아래에서 원문을 보여준다
    }
    throw new Error(
      typeof detail === "string"
        ? detail
        : `${res.status} ${res.statusText}: ${text}`,
    );
  }
  return res.json() as Promise<T>;
}

export interface BacktestRunRequest {
  /** 종목코드 또는 종목명 */
  symbol: string;
  start_date?: string;
  end_date?: string;
  strategy_params?: Record<string, unknown>;
}

export interface BacktestRunResponse {
  run_id: string;
  status: string;
  /** 실제로 조회한 종목코드 */
  symbol: string;
  /** 이름을 확인하지 않고 코드로 조회했으면 null */
  name: string | null;
}

export interface BacktestStatusResponse {
  run_id: string;
  status: "running" | "completed" | "failed";
  created_at: string;
  completed_at?: string;
  error_msg?: string;
}

export interface BacktestMetrics {
  /** 청산된 거래가 없으면 null */
  win_rate: number | null;
  /** 손실 거래가 없으면 계산할 수 없어 null */
  profit_loss_ratio: number | null;
  mdd: number;
  sharpe_ratio: number;
  total_trades: number;
  annualized_return: number;
}

export interface BacktestResultResponse {
  run_id: string;
  status: "running" | "completed" | "failed";
  metrics?: BacktestMetrics;
  trades_count: number;
  equity_curve: number[];
  unfilled_signals_count: number;
  /** 실제로 계산에 쓴 기간 — 요청한 기간보다 짧을 수 있다 */
  start_date: string | null;
  end_date: string | null;
  open_position: boolean;
}

export const backtestApi = {
  run: (req: BacktestRunRequest) =>
    request<BacktestRunResponse>("/backtest/run", {
      method: "POST",
      body: JSON.stringify(req),
    }),

  status: (runId: string) =>
    request<BacktestStatusResponse>(`/backtest/status/${runId}`),

  results: (runId: string) =>
    request<BacktestResultResponse>(`/backtest/results/${runId}`),
};

export async function pollUntilDone(
  runId: string,
  onStatus: (s: BacktestStatusResponse) => void,
  intervalMs = 1500,
  timeoutMs = 120_000,
  signal?: AbortSignal,
): Promise<BacktestResultResponse> {
  const deadline = Date.now() + timeoutMs;

  while (Date.now() < deadline) {
    if (signal?.aborted) throw new Error("백테스트 폴링 취소됨");

    const s = await backtestApi.status(runId);
    onStatus(s);
    if (s.status === "failed") {
      throw new Error(s.error_msg ?? "백테스트가 실패했습니다.");
    }
    if (s.status === "completed") {
      return backtestApi.results(runId);
    }

    await new Promise<void>((resolve, reject) => {
      const id = setTimeout(resolve, intervalMs);
      signal?.addEventListener("abort", () => {
        clearTimeout(id);
        reject(new Error("백테스트 폴링 취소됨"));
      });
    });
  }
  throw new Error("백테스트 타임아웃 (2분 초과)");
}
