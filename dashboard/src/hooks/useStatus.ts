import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { BotStatus } from "../api/types";

export function useStatus(intervalMs = 3000) {
  const [status, setStatus] = useState<BotStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastOkAt, setLastOkAt] = useState<number | null>(null);

  // 폴링(3초)보다 타임아웃(10초)이 길어 옛 요청이 나중에 끝날 수 있다 — 최신 요청의 결과만 반영
  const seqRef = useRef(0);
  const appliedRef = useRef(0);

  const refresh = useCallback(() => {
    const seq = ++seqRef.current;
    api
      .getStatus()
      .then((s) => {
        if (seq < appliedRef.current) return;
        appliedRef.current = seq;
        setStatus(s);
        setError(null);
        setLastOkAt(Date.now());
      })
      .catch((e: unknown) => {
        if (seq < appliedRef.current) return;
        appliedRef.current = seq;
        setError(e instanceof Error ? e.message : String(e));
      });
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, intervalMs);
    return () => clearInterval(id);
  }, [refresh, intervalMs]);

  // 가장 최근 폴링이 실패했으면 status는 마지막 성공값일 뿐 현재 상태가 아니다
  return { status, error, isStale: error !== null, lastOkAt, refetch: refresh };
}
