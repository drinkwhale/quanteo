import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { FillItem } from "../api/types";

export function useFills(intervalMs = 10000) {
  const [fills, setFills] = useState<FillItem[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);

  // 폴링 간격보다 요청 타임아웃이 길어서, 늦게 온 이전 응답이 최신 응답(예: 취소 직후 refetch)을 덮지 않게 한다
  const seq = useRef(0);

  const refresh = useCallback(() => {
    const mine = ++seq.current;
    api
      .getFills(100)
      .then((res) => {
        if (mine !== seq.current) return;
        setFills(res.items);
        setTotal(res.total);
        setError(null);
      })
      .catch((e: unknown) => {
        if (mine !== seq.current) return;
        setError(e instanceof Error ? e.message : String(e));
      });
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, intervalMs);
    return () => clearInterval(id);
  }, [refresh, intervalMs]);

  return { fills, total, error, refetch: refresh };
}
