/**
 * Tests for the ErrorBoundary component.
 *
 * Covers:
 * 1. Renders children when no error is thrown
 * 2. Catches a render error and shows the default fallback UI
 * 3. "Try again" button resets the boundary so children render again
 * 4. componentDidCatch emits a structured telemetry payload to console.error
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import ErrorBoundary from "../components/ErrorBoundary";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

// Helper: a component that unconditionally throws during render
function Bomb({ shouldThrow }: { shouldThrow: boolean }) {
  if (shouldThrow) {
    throw new Error("Test render error");
  }
  return <div>Safe content</div>;
}

describe("ErrorBoundary", () => {
  it("renders children when no error is thrown", () => {
    render(
      <ErrorBoundary>
        <div>ok</div>
      </ErrorBoundary>
    );
    expect(screen.getByText("ok")).toBeDefined();
    expect(screen.queryByText("Something went wrong")).toBeNull();
  });

  it("catches a render error and shows the fallback UI", () => {
    // Suppress React's own console.error output for error boundaries
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});

    render(
      <ErrorBoundary>
        <Bomb shouldThrow={true} />
      </ErrorBoundary>
    );

    expect(screen.getByText("Something went wrong")).toBeDefined();
    expect(screen.queryByText("Safe content")).toBeNull();
    spy.mockRestore();
  });

  it("shows the error message in the fallback pre block", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});

    render(
      <ErrorBoundary>
        <Bomb shouldThrow={true} />
      </ErrorBoundary>
    );

    expect(screen.getByText("Test render error")).toBeDefined();
  });

  it("resets the boundary when Try again is clicked", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const user = userEvent.setup();

    // Use a stateful wrapper so we can stop throwing after reset
    let shouldThrow = true;
    function Wrapper() {
      return <Bomb shouldThrow={shouldThrow} />;
    }

    const { rerender } = render(
      <ErrorBoundary>
        <Wrapper />
      </ErrorBoundary>
    );

    // Boundary has caught; fallback is visible
    expect(screen.getByText("Something went wrong")).toBeDefined();

    // Stop throwing before reset so re-render succeeds
    shouldThrow = false;
    await user.click(screen.getByRole("button", { name: /try again/i }));

    // Re-render with non-throwing child after reset
    rerender(
      <ErrorBoundary>
        <div>Recovered</div>
      </ErrorBoundary>
    );

    expect(screen.queryByText("Something went wrong")).toBeNull();
    expect(screen.getByText("Recovered")).toBeDefined();
  });

  it("logs a structured telemetry payload via console.error", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});

    render(
      <ErrorBoundary>
        <Bomb shouldThrow={true} />
      </ErrorBoundary>
    );

    // Find the call that starts with "[ErrorBoundary]"
    const boundaryCall = spy.mock.calls.find(
      (args) => typeof args[0] === "string" && args[0] === "[ErrorBoundary]"
    );
    expect(boundaryCall).toBeDefined();
    const payload = boundaryCall![1] as Record<string, unknown>;
    expect(typeof payload.message).toBe("string");
    expect(typeof payload.componentStack).toBe("string");
    expect(typeof payload.timestamp).toBe("string");
  });

  it("renders a custom fallback when the fallback prop is provided", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});

    render(
      <ErrorBoundary fallback={<div>Custom fallback UI</div>}>
        <Bomb shouldThrow={true} />
      </ErrorBoundary>
    );

    expect(screen.getByText("Custom fallback UI")).toBeDefined();
    expect(screen.queryByText("Something went wrong")).toBeNull();
  });
});
