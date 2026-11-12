import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createStreamSocket } from "../api/client";
import { useStream } from "./useStream";

vi.mock("../api/client", () => ({ createStreamSocket: vi.fn() }));

describe("useStream", () => {
  let emit: (msg: unknown) => void = () => {};

  beforeEach(() => {
    vi.mocked(createStreamSocket).mockImplementation((onMessage) => {
      emit = onMessage;
      return { close: vi.fn() } as unknown as WebSocket;
    });
  });

  it("JSON null 프레임은 예외 없이 무시되고 로그에 쌓이지 않는다", () => {
    const { result } = renderHook(() => useStream());

    act(() => emit(null));
    act(() => emit({ event_type: "signal" }));

    expect(result.current.logs).toHaveLength(1);
    expect(result.current.logs[0].event_type).toBe("signal");
  });
});
