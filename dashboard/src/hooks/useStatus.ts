import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BotStatus } from "../api/types";

export function useStatus(intervalMs = 3000) {
  const [status, setStatus] = useState<BotStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastOkAt, setLastOkAt] = useState<number | null>(null);

  const refresh = useCallback(() => {
    api
      .getStatus()
      .then((s) => {
        setStatus(s);
        setError(null);
        setLastOkAt(Date.now());
      })
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : String(e)),
      );
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, intervalMs);
    return () => clearInterval(id);
  }, [refresh, intervalMs]);

  // 가장 최근 폴링이 실패했으면 status는 마지막 성공값일 뿐 현재 상태가 아니다
  return { status, error, isStale: error !== null, lastOkAt, refetch: refresh };
}
