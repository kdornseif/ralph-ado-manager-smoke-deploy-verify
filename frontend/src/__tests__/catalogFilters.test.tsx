/**
 * Frontend tests for the catalog filter controls on ChangeCatalogPage.
 *
 * Covers:
 * 1. Initial load: listChangeSets called once with no filter params; both fixtures rendered
 * 2. Entry point filter -- selecting "Prompt" passes entry_point: "prompt"
 * 3. Entry point filter -- selecting "PR" passes entry_point: "pr"
 * 4. Entry point filter -- reset to "All" omits entry_point param
 * 5. Artifact filter -- typing a value passes artifact: <typed value>
 * 6. Artifact filter -- clearing the value omits artifact param
 * 7. Combined filters -- both entry_point and artifact passed together
 *
 * All API calls are intercepted via vi.mock; no live server is needed.
 * Real timers are used so waitFor can poll normally through the 300 ms debounce.
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ChangeCatalogPage from "../pages/ChangeCatalogPage";
import type { ChangeSet } from "../types";

// ---------------------------------------------------------------------------
// Mock the API module
// ---------------------------------------------------------------------------

vi.mock("../api/changeSets", () => ({
  listChangeSets: vi.fn(),
}));

import * as api from "../api/changeSets";

const mockList = vi.mocked(api.listChangeSets);

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const CS_PROMPT: ChangeSet = {
  id: "cs-prompt",
  title: "Prompt Change Set",
  description: "Created from a prompt",
  entry_point: "prompt",
  requested_by: "alice",
  change_payload: null,
  affected_artifacts: ["Custom.StoryPoints"],
  status: "proposed",
  iac_pr_url: null,
  target_environment: "sandbox",
  promoted_at: null,
  created_at: "2026-01-01T00:00:00.000Z",
  updated_at: "2026-01-01T00:00:00.000Z",
};

const CS_PR: ChangeSet = {
  id: "cs-pr",
  title: "PR Change Set",
  description: "Created from a pull request",
  entry_point: "pr",
  requested_by: "bob",
  change_payload: null,
  affected_artifacts: ["Custom.Priority"],
  status: "approved",
  iac_pr_url: null,
  target_environment: "sandbox",
  promoted_at: null,
  created_at: "2026-01-02T00:00:00.000Z",
  updated_at: "2026-01-02T00:00:00.000Z",
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** Timeout in ms given to waitFor -- long enough to outlast the 300 ms debounce. */
const DEBOUNCE_TIMEOUT = 2000;

function renderPage() {
  return render(
    <MemoryRouter>
      <ChangeCatalogPage />
    </MemoryRouter>
  );
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("ChangeCatalogPage -- filter controls", () => {
  beforeEach(() => {
    mockList.mockResolvedValue([CS_PROMPT, CS_PR]);
  });

  afterEach(() => {
    vi.clearAllMocks();
    cleanup();
  });

  it("initial load calls listChangeSets once and renders both fixtures", async () => {
    renderPage();

    await waitFor(
      () => {
        expect(screen.getByText("Prompt Change Set")).toBeInTheDocument();
        expect(screen.getByText("PR Change Set")).toBeInTheDocument();
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );

    expect(mockList).toHaveBeenCalledTimes(1);
    expect(mockList).toHaveBeenCalledWith(
      expect.objectContaining({ entry_point: undefined, artifact: undefined })
    );
  });

  it("selecting 'Prompt' passes entry_point: 'prompt'", async () => {
    const user = userEvent.setup();
    renderPage();

    // Wait for initial load
    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_TIMEOUT });

    mockList.mockResolvedValue([CS_PROMPT]);
    await user.selectOptions(screen.getByRole("combobox", { name: /filter by entry point/i }), "prompt");

    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall).toMatchObject({ entry_point: "prompt" });
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );
  });

  it("selecting 'PR' passes entry_point: 'pr'", async () => {
    const user = userEvent.setup();
    renderPage();

    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_TIMEOUT });

    mockList.mockResolvedValue([CS_PR]);
    await user.selectOptions(screen.getByRole("combobox", { name: /filter by entry point/i }), "pr");

    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall).toMatchObject({ entry_point: "pr" });
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );
  });

  it("resetting entry point to 'All' omits entry_point param", async () => {
    const user = userEvent.setup();
    renderPage();

    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_TIMEOUT });

    // Select Prompt first
    mockList.mockResolvedValue([CS_PROMPT]);
    await user.selectOptions(screen.getByRole("combobox", { name: /filter by entry point/i }), "prompt");
    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall?.entry_point).toBe("prompt");
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );

    // Reset to All
    mockList.mockResolvedValue([CS_PROMPT, CS_PR]);
    const callCountBefore = mockList.mock.calls.length;
    await user.selectOptions(screen.getByRole("combobox", { name: /filter by entry point/i }), "");

    await waitFor(
      () => {
        expect(mockList.mock.calls.length).toBeGreaterThan(callCountBefore);
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall?.entry_point).toBeUndefined();
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );
  });

  it("typing an artifact value passes artifact param", async () => {
    const user = userEvent.setup();
    renderPage();

    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_TIMEOUT });

    mockList.mockResolvedValue([CS_PROMPT]);
    await user.type(screen.getByRole("searchbox", { name: /filter by artifact/i }), "StoryPoints");

    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall?.artifact).toBe("StoryPoints");
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );
  });

  it("clearing the artifact input omits artifact param", async () => {
    const user = userEvent.setup();
    renderPage();

    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_TIMEOUT });

    // Type a value first
    mockList.mockResolvedValue([CS_PROMPT]);
    await user.type(screen.getByRole("searchbox", { name: /filter by artifact/i }), "Foo");
    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall?.artifact).toBe("Foo");
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );

    // Clear the input
    mockList.mockResolvedValue([CS_PROMPT, CS_PR]);
    const callCountBefore = mockList.mock.calls.length;
    await user.clear(screen.getByRole("searchbox", { name: /filter by artifact/i }));

    await waitFor(
      () => {
        expect(mockList.mock.calls.length).toBeGreaterThan(callCountBefore);
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall?.artifact).toBeUndefined();
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );
  });

  it("combined filters pass both entry_point and artifact", async () => {
    const user = userEvent.setup();
    renderPage();

    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_TIMEOUT });

    // Select entry point
    mockList.mockResolvedValue([CS_PROMPT]);
    await user.selectOptions(screen.getByRole("combobox", { name: /filter by entry point/i }), "prompt");
    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall?.entry_point).toBe("prompt");
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );

    // Type artifact filter
    await user.type(screen.getByRole("searchbox", { name: /filter by artifact/i }), "StoryPoints");

    await waitFor(
      () => {
        const lastCall = mockList.mock.calls[mockList.mock.calls.length - 1][0];
        expect(lastCall).toMatchObject({ entry_point: "prompt", artifact: "StoryPoints" });
      },
      { timeout: DEBOUNCE_TIMEOUT }
    );
  });
});
