import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null, errorInfo: null };

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    const payload = {
      message: error.message,
      stack: error.stack,
      componentStack: errorInfo.componentStack,
      timestamp: new Date().toISOString(),
    };
    console.error("[ErrorBoundary]", payload);
    this.setState({ errorInfo });
  }

  reset = () => {
    this.setState({ hasError: false, error: null, errorInfo: null });
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback != null) {
        return this.props.fallback;
      }
      return (
        <div
          role="alert"
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            minHeight: "60vh",
            padding: "2rem",
            textAlign: "center",
          }}
        >
          <h2>Something went wrong</h2>
          <p>An unexpected error occurred. You can try to recover by clicking the button below.</p>
          {this.state.error && (
            <pre
              style={{
                maxWidth: "40rem",
                overflow: "auto",
                background: "#f5f5f5",
                padding: "1rem",
                borderRadius: "4px",
                fontSize: "0.85rem",
                textAlign: "left",
              }}
            >
              {this.state.error.message}
            </pre>
          )}
          <button onClick={this.reset} style={{ marginTop: "1rem" }}>
            Try again
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}
