import type {
  ApiResponse,
  BalanceInfo,
  BotStatus,
  FillList,
  IndexQuoteResponse,
  MarketStatus,
  OrderCancelResponse,
  OrderList,
  OrderModifyResponse,
  PositionList,
  RiskMetrics,
  StockNameList,
  WatchlistResponse,
} from "./types";

const BASE = "/api";

export const REQUEST_TIMEOUT_MS = 10_000;

/**
 * 백엔드가 응답 없이 매달려도 호출자(킬 버튼 등)가 영원히 대기하지 않도록 타임아웃을 건다.
 * shortcut: 헤더 수신까지만 감시한다(본문 수신 중 정지는 못 잡음) — 필요해지면 본문 읽기까지 확장.
 */
export async function fetchWithTimeout(
  input: string,
  init?: RequestInit,
): Promise<Response> {
  const controller = new AbortController();
  const secs = REQUEST_TIMEOUT_MS / 1000;
  // 변경 요청은 클라이언트가 끊은 뒤에도 서버에서 처리됐을 수 있어 "실패"로 단정하지 않는다
  const isRead = (init?.method ?? "GET").toUpperCase() === "GET";
  const timer = setTimeout(
    () =>
      controller.abort(
        new Error(
          isRead
            ? `요청 시간 초과 (${secs}초)`
            : `응답 없음 (${secs}초) — 처리됐을 수 있으니 목록·상태를 확인하세요`,
        ),
      ),
    REQUEST_TIMEOUT_MS,
  );
  // 호출자가 넘긴 signal도 존중한다
  const caller = init?.signal;
  const forward = () => controller.abort(caller?.reason);
  if (caller?.aborted) forward();
  else caller?.addEventListener("abort", forward, { once: true });
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
    caller?.removeEventListener("abort", forward);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetchWithTimeout(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getStatus: () => request<BotStatus>("/status"),
  getPositions: (limit = 50) =>
    request<PositionList>(`/positions?limit=${limit}`),
  getOrders: (limit = 100, status?: string) => {
    const qs = status ? `?limit=${limit}&status=${status}` : `?limit=${limit}`;
    return request<OrderList>(`/orders${qs}`);
  },
  pause: () => request<ApiResponse>("/control/pause", { method: "POST" }),
  resume: () => request<ApiResponse>("/control/resume", { method: "POST" }),
  kill: () => request<ApiResponse>("/control/kill", { method: "POST" }),

  // T056 — 체결·마켓·주문관리
  getFills: (count = 100) => request<FillList>(`/trades?count=${count}`),
  getMarketStatus: () => request<MarketStatus>("/market-status"),
  getRiskMetrics: () => request<RiskMetrics>("/risk-metrics"),
  getBalance: () => request<BalanceInfo>("/balance"),
  getIndices: () => request<IndexQuoteResponse>("/indices"),
  getWatchlist: () => request<WatchlistResponse>("/watchlist"),
  getStockNames: (symbols: string[]) =>
    request<StockNameList>(
      `/stock-names?symbols=${encodeURIComponent(symbols.join(","))}`,
    ),
  cancelOrder: (orderId: string) =>
    request<OrderCancelResponse>(`/orders/${orderId}/cancel`, {
      method: "POST",
    }),
  modifyOrder: (
    orderId: string,
    body: {
      order_type: string;
      quantity?: number;
      price?: number;
      confirm_high_value?: boolean;
    },
  ) =>
    request<OrderModifyResponse>(`/orders/${orderId}/modify`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

// WebSocket URL: vite proxy /stream → ws://localhost:8000/stream
export function createStreamSocket(
  onMessage: (msg: unknown) => void,
): WebSocket {
  const wsUrl = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/stream`;
  const ws = new WebSocket(wsUrl);
  ws.onmessage = (e) => {
    let msg: unknown;
    try {
      msg = JSON.parse(e.data as string);
    } catch {
      return; // non-JSON frame 무시
    }
    // 핸들러 예외는 삼키지 않는다 — 파싱 실패와 구분
    onMessage(msg);
  };
  return ws;
}
