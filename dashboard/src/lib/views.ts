export type ViewId = "desk" | "chart" | "bot" | "watchlist";

/** 화면 목록 — id는 URL 해시(#desk 등)로 그대로 쓰인다. */
export const VIEWS: readonly { id: ViewId; label: string }[] = [
  { id: "desk", label: "운용" },
  { id: "chart", label: "차트" },
  { id: "bot", label: "전략·봇" },
  { id: "watchlist", label: "관심종목" },
];

/** 종목 차트로 가는 해시 링크 — #chart/005930. 종목도 URL에 있어 새로고침·뒤로가기가 그대로 동작한다. */
export function chartHref(symbol: string): string {
  return `#chart/${encodeURIComponent(symbol)}`;
}

/** 해시를 화면 id와 (차트 화면이면) 종목 코드로 나눈다. 모르는 화면은 운용(desk)으로. */
export function parseHash(hash: string): {
  view: ViewId;
  symbol: string | null;
} {
  const [id, rawSymbol] = hash.replace(/^#/, "").split("/", 2);
  const view = VIEWS.find((v) => v.id === id)?.id ?? "desk";
  return { view, symbol: view === "chart" ? decodeSymbol(rawSymbol) : null };
}

// 손으로 고친 URL(#chart/%E0%A4)이 렌더 중 URIError로 화면 전체를 죽이지 않게 한다
function decodeSymbol(raw: string | undefined): string | null {
  if (!raw) return null;
  try {
    return decodeURIComponent(raw);
  } catch {
    return null;
  }
}
