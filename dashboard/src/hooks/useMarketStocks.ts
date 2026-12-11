import { useEffect, useState } from "react";
import { fetchWithTimeout } from "../api/client";

export type MarketSort = "trading_value" | "volume" | "uptrend" | "downtrend";

export interface MarketStock {
  symbol: string;
  price: number;
  change_rate: number;
  trading_volume: number;
  trading_value: number;
  timestamp: string;
}

interface UseMarketStocksResult {
  stocks: MarketStock[];
  sortBy: MarketSort;
  setSortBy: (sort: MarketSort) => void;
  isLoading: boolean;
  error: string | null;
  lastUpdated: string | null;
}

export function useMarketStocks(
  pollInterval: number = 30000,
): UseMarketStocksResult {
  const [stocks, setStocks] = useState<MarketStock[]>([]);
  const [sortBy, setSortBy] = useState<MarketSort>("trading_value");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  // 정렬 변경·주기 갱신을 한 effect로 묶는다 — 정렬이 바뀌면 이전 정렬의 늦은 응답은 alive=false로 버려진다
  useEffect(() => {
    let alive = true;
    const load = async () => {
      setIsLoading(true);
      setError(null);
      try {
        const response = await fetchWithTimeout(
          `/api/market-stocks?sort_by=${sortBy}&limit=10`,
        );
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const data = await response.json();
        if (!alive) return;
        setStocks(data.data || []);
        setLastUpdated(data.timestamp);
      } catch (err) {
        if (!alive) return;
        setError(err instanceof Error ? err.message : "마켓 데이터 조회 실패");
        setStocks([]);
      } finally {
        if (alive) setIsLoading(false);
      }
    };
    load();
    const timer = setInterval(load, pollInterval);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [sortBy, pollInterval]);

  return {
    stocks,
    sortBy,
    setSortBy,
    isLoading,
    error,
    lastUpdated,
  };
}
