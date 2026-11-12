import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

let shouldThrow = true;

const swallowWindowError = (e: ErrorEvent) => e.preventDefault();

function Bomb() {
  if (shouldThrow) throw new Error("폭발");
  return <p>정상 화면</p>;
}

describe("ErrorBoundary", () => {
  beforeEach(() => {
    shouldThrow = true;
    // React가 렌더 예외마다 찍는 console.error로 테스트 출력이 지저분해지는 것을 막는다
    vi.spyOn(console, "error").mockImplementation(() => {});
    // jsdom은 렌더 중 던져진 예외를 처리되지 않은 에러로 보고해 스택을 stderr에 찍는다 — 취소해서 막는다
    window.addEventListener("error", swallowWindowError);
  });
  afterEach(() => {
    window.removeEventListener("error", swallowWindowError);
    vi.restoreAllMocks();
  });

  it("자식이 throw하면 대체 화면이 뜨고 경계 밖 요소는 남는다", () => {
    render(
      <>
        <button>킬</button>
        <ErrorBoundary label="종목 차트">
          <Bomb />
        </ErrorBoundary>
      </>,
    );

    expect(
      screen.getByText("종목 차트 화면을 그리다 오류가 났습니다 — 폭발"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "킬" })).toBeInTheDocument();
  });

  it("다시 시도를 누르면 자식을 다시 그린다", () => {
    render(
      <ErrorBoundary label="종목 차트">
        <Bomb />
      </ErrorBoundary>,
    );
    shouldThrow = false;
    fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));

    expect(screen.getByText("정상 화면")).toBeInTheDocument();
  });
});
