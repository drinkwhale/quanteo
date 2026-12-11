import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { BotStatus } from "../api/types";
import { BotControls } from "./BotControls";

vi.mock("../api/client", () => ({
  api: {
    kill: vi.fn(),
    pause: vi.fn(),
    resume: vi.fn(),
  },
}));

const RUNNING: BotStatus = {
  running: true,
  halt_level: "none",
  env: "vps",
  market: "domestic",
  uptime_seconds: 60,
  started_at: null,
};

describe("BotControls", () => {
  beforeEach(() => {
    vi.mocked(api.kill).mockReset();
    vi.mocked(api.pause).mockReset();
    vi.mocked(api.resume).mockReset();
  });

  // T087 완료조건: 킬스위치 클릭 → dialog 열림 → 확인 → API 호출
  it("킬스위치 클릭 → dialog 열림 → 확인 클릭 → kill API 호출 후 상태를 다시 읽는다", async () => {
    vi.mocked(api.kill).mockResolvedValue({ success: true, message: "완료" });
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(<BotControls status={RUNNING} onAction={onAction} />);

    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    expect(dialog.hasAttribute("open")).toBe(false);

    await user.click(screen.getByRole("button", { name: "킬스위치" }));
    expect(dialog.hasAttribute("open")).toBe(true);

    await user.click(screen.getByRole("button", { name: "킬스위치 활성화" }));

    await waitFor(() => expect(api.kill).toHaveBeenCalledTimes(1));
    expect(onAction).toHaveBeenCalledTimes(1);
  });

  // T087 완료조건: ESC → dialog 닫힘 + API 미호출
  it("ESC(cancel 이벤트) → dialog 닫힘 + kill API 미호출", async () => {
    const user = userEvent.setup();

    render(<BotControls status={RUNNING} onAction={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "킬스위치" }));

    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    expect(dialog.hasAttribute("open")).toBe(true);

    // jsdom은 native ESC → cancel 이벤트를 자동 발생시키지 않으므로 수동 dispatch
    fireEvent(dialog, new Event("cancel", { cancelable: true }));

    await waitFor(() => expect(dialog.hasAttribute("open")).toBe(false));
    expect(api.kill).not.toHaveBeenCalled();
  });

  it("가동 중에는 일시정지를, 일시정지 상태에서는 재개를 보여준다", () => {
    const { rerender } = render(
      <BotControls status={RUNNING} onAction={vi.fn()} />,
    );
    expect(screen.getByRole("button", { name: "일시정지" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "재개" })).toBeNull();

    rerender(
      <BotControls
        status={{ ...RUNNING, halt_level: "pause" }}
        onAction={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "재개" })).toBeEnabled();
  });

  it("킬 상태에서는 토글이 비활성이고 이유를 title로 알리며 api를 호출하지 않는다", async () => {
    const user = userEvent.setup();
    render(
      <BotControls
        status={{ ...RUNNING, halt_level: "kill" }}
        onAction={vi.fn()}
      />,
    );

    const toggle = screen.getByRole("button", { name: "재개" });
    expect(toggle).toBeDisabled();
    expect(toggle).toHaveAttribute(
      "title",
      "킬 상태는 재개로 풀리지 않습니다. 봇을 재시작해야 합니다.",
    );
    expect(screen.getByRole("button", { name: "킬스위치" })).toBeDisabled();

    await user.click(toggle);
    expect(document.querySelector("dialog")?.hasAttribute("open")).toBe(false);
    expect(api.resume).not.toHaveBeenCalled();
    expect(api.pause).not.toHaveBeenCalled();
  });

  it("API가 실패하면 실패 메시지를 남기고 상태를 다시 읽지 않는다", async () => {
    vi.mocked(api.pause).mockRejectedValue(
      new Error("503 Service Unavailable"),
    );
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(<BotControls status={RUNNING} onAction={onAction} />);

    await user.click(screen.getByRole("button", { name: "일시정지" }));
    // 다이얼로그 확인 버튼도 이름이 "일시정지"라 dialog 안에서 찾는다
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    const confirm = Array.from(dialog.querySelectorAll("button")).find(
      (b) => b.textContent === "일시정지",
    ) as HTMLButtonElement;
    await user.click(confirm);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "503 Service Unavailable",
      ),
    );
    expect(onAction).not.toHaveBeenCalled();
  });

  it("킬 다이얼로그는 매도 주문이 계속 나간다고 안내한다", async () => {
    const user = userEvent.setup();
    render(<BotControls status={RUNNING} onAction={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "킬스위치" }));

    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    expect(dialog).toHaveTextContent("매도 주문(손절·청산)은 계속 나갑니다");
    expect(dialog).toHaveTextContent("봇을 재시작해야 합니다");
    expect(dialog).not.toHaveTextContent("직접 재개");
  });

  it("일시정지 다이얼로그는 매도 주문이 계속 나간다고 안내한다", async () => {
    const user = userEvent.setup();
    render(<BotControls status={RUNNING} onAction={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "일시정지" }));

    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    expect(dialog).toHaveTextContent("매도 주문(손절·청산)은 계속 나가고");
  });

  async function confirmInDialog(
    user: ReturnType<typeof userEvent.setup>,
    label: string,
  ) {
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    const confirm = Array.from(dialog.querySelectorAll("button")).find(
      (b) => b.textContent === label,
    ) as HTMLButtonElement;
    await user.click(confirm);
  }

  it.each([
    ["none", "일시정지", "pause"],
    ["reduce", "일시정지", "pause"],
    ["pause", "재개", "resume"],
  ] as const)(
    "halt_level=%s 에서 토글을 확인하면 api.%3$s가 호출된다",
    async (halt, label, method) => {
      vi.mocked(api[method]).mockResolvedValue({ success: true, message: "" });
      const user = userEvent.setup();

      render(
        <BotControls
          status={{ ...RUNNING, halt_level: halt }}
          onAction={vi.fn()}
        />,
      );
      await user.click(screen.getByRole("button", { name: label }));
      await confirmInDialog(user, label);

      await waitFor(() => expect(api[method]).toHaveBeenCalledTimes(1));
      const other = method === "pause" ? "resume" : "pause";
      expect(api[other]).not.toHaveBeenCalled();
    },
  );

  it.each([
    ["prod", true],
    ["vps", false],
  ] as const)("env=%s 일 때 실전투자 경고 표시는 %s", async (env, warned) => {
    const user = userEvent.setup();
    render(<BotControls status={{ ...RUNNING, env }} onAction={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "일시정지" }));

    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    if (warned) expect(dialog).toHaveTextContent("실전투자 환경입니다");
    else expect(dialog).not.toHaveTextContent("실전투자 환경입니다");
  });

  it("HTTP 200이어도 success=false면 실패 피드백을 띄우고 상태를 다시 읽지 않는다", async () => {
    vi.mocked(api.pause).mockResolvedValue({
      success: false,
      message: "이미 정지 상태",
    });
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(<BotControls status={RUNNING} onAction={onAction} />);
    await user.click(screen.getByRole("button", { name: "일시정지" }));
    await confirmInDialog(user, "일시정지");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("실패 — 이미 정지 상태");
    expect(onAction).not.toHaveBeenCalled();
  });

  it("요청이 진행 중일 때는 두 버튼이 비활성화된다", async () => {
    vi.mocked(api.pause).mockReturnValue(new Promise(() => {}));
    const user = userEvent.setup();

    render(<BotControls status={RUNNING} onAction={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "일시정지" }));
    await confirmInDialog(user, "일시정지");

    expect(
      await screen.findByRole("button", { name: "처리 중…" }),
    ).toBeDisabled();
    expect(screen.getByRole("button", { name: "킬스위치" })).toBeDisabled();
  });

  describe("상태 조회가 실패한 경우(isStale)", () => {
    it("라벨 대신 '상태 확인 불가'를 보이고 토글은 막고 킬은 열어 둔다", () => {
      render(
        <BotControls
          status={RUNNING}
          isStale
          lastOkAt={new Date(2026, 10, 12, 9, 5, 3).getTime()}
          onAction={vi.fn()}
        />,
      );

      expect(screen.getByText("상태 확인 불가")).toBeInTheDocument();
      expect(screen.queryByText("가동 중")).toBeNull();
      expect(screen.getByText("마지막 확인 09:05:03")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "일시정지" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "킬스위치" })).toBeEnabled();
    });

    it("마지막 halt_level이 kill이어도 킬 버튼은 활성이다 (현재 상태를 모르므로)", () => {
      render(
        <BotControls
          status={{ ...RUNNING, halt_level: "kill" }}
          isStale
          onAction={vi.fn()}
        />,
      );

      expect(screen.getByRole("button", { name: "킬스위치" })).toBeEnabled();
    });

    it("status가 null이어도 킬 다이얼로그에 환경 미확인 경고가 뜬다", async () => {
      const user = userEvent.setup();
      render(<BotControls status={null} isStale onAction={vi.fn()} />);

      expect(screen.getByText("상태 확인 불가")).toBeInTheDocument();
      expect(screen.queryByText("연결 중…")).toBeNull();

      await user.click(screen.getByRole("button", { name: "킬스위치" }));

      const dialog = document.querySelector("dialog") as HTMLDialogElement;
      expect(dialog).toHaveTextContent(
        "환경을 확인하지 못했습니다. 실전 계좌일 수 있습니다.",
      );
    });
  });
});
