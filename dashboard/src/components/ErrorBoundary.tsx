import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  label?: string;
}

interface State {
  error: Error | null;
}

/** 한 화면의 렌더 예외가 앱 전체(헤더의 킬 버튼 포함)를 지우지 못하게 막는다. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("view render failed", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div role="alert" className="state-err">
        <p>
          {this.props.label ?? "이"} 화면을 그리다 오류가 났습니다 —{" "}
          {error.message}
        </p>
        <button
          type="button"
          className="btn mt-2"
          onClick={() => this.setState({ error: null })}
        >
          다시 시도
        </button>
      </div>
    );
  }
}
