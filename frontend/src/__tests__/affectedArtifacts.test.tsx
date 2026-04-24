import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import ChangeSetDetailPage from "../pages/ChangeSetDetailPage";
import type { ChangeSet } from "../types";

vi.mock("../api/changeSets", () => ({
  getChangeSet: vi.fn(),
  patchAffectedArtifacts: vi.fn(),
  getInterestedParties: vi.fn(),
}));

import * as api from "../api/changeSets";

const mockGet = vi.mocked(api.getChangeSet);
const mockPatch = vi.mocked(api.patchAffectedArtifacts);
const mockGetInterestedParties = vi.mocked(api.getInterestedParties);

const CS_WITH_ARTIFACTS: ChangeSet = {
  id: "cs-1",
  title: "Test",
  description: "",
  entry_point: "prompt",
  requested_by: "tester",
  change_payload: null,
  affected_artifacts: ["Custom.A", "Custom.B"],
  status: "proposed",
  iac_pr_url: null,
  target_environment: "sandbox",
  promoted_at: null,
  created_at: "2026-01-01T00:00:00.000Z",
  updated_at: "2026-01-01T00:00:00.000Z",
};

const CS_NO_ARTIFACTS: ChangeSet = {
  ...CS_WITH_ARTIFACTS,
  id: "cs-2",
  affected_artifacts: null,
};

function renderDetailPage(id: string) {
  return render(
    <MemoryRouter initialEntries={[`/change-sets/${id}`]}>
      <Routes>
        <Route path="/change-sets/:id" element={<ChangeSetDetailPage />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("ChangeSetDetailPage -- affected_artifacts editing", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  // Ensure getInterestedParties always resolves so proposed-status renders don't error.
  beforeEach(() => {
    mockGetInterestedParties.mockResolvedValue({ subscribers: [] });
  });

  it("renders existing artifact tags", async () => {
    mockGet.mockResolvedValueOnce(CS_WITH_ARTIFACTS);

    renderDetailPage("cs-1");

    await waitFor(() => expect(mockGet).toHaveBeenCalled());

    expect(screen.getByText("Custom.A")).toBeInTheDocument();
    expect(screen.getByText("Custom.B")).toBeInTheDocument();
  });

  it("shows empty-state placeholder when no artifacts are tagged", async () => {
    mockGet.mockResolvedValueOnce(CS_NO_ARTIFACTS);

    renderDetailPage("cs-2");

    await waitFor(() => expect(mockGet).toHaveBeenCalled());

    // Multiple fields may show "(none)"; confirm at least one exists (the artifacts placeholder)
    // and that no artifact Remove buttons are rendered.
    expect(screen.getAllByText("(none)").length).toBeGreaterThan(0);
    expect(screen.queryByLabelText(/Remove/)).not.toBeInTheDocument();
  });

  it("adds an artifact and calls API with updated list", async () => {
    mockGet.mockResolvedValueOnce(CS_WITH_ARTIFACTS);
    const updated: ChangeSet = { ...CS_WITH_ARTIFACTS, affected_artifacts: ["Custom.A", "Custom.B", "Custom.C"] };
    mockPatch.mockResolvedValueOnce(updated);

    renderDetailPage("cs-1");

    await waitFor(() => expect(mockGet).toHaveBeenCalled());

    const input = screen.getByPlaceholderText("e.g. Custom.StoryPoints");
    await userEvent.type(input, "Custom.C");
    const addBtn = screen.getByRole("button", { name: /add/i });
    await userEvent.click(addBtn);

    await waitFor(() =>
      expect(mockPatch).toHaveBeenCalledWith("cs-1", ["Custom.A", "Custom.B", "Custom.C"])
    );
    expect(screen.getByText("Custom.C")).toBeInTheDocument();
  });

  it("removes an artifact and calls API with updated list", async () => {
    mockGet.mockResolvedValueOnce(CS_WITH_ARTIFACTS);
    const updated: ChangeSet = { ...CS_WITH_ARTIFACTS, affected_artifacts: ["Custom.B"] };
    mockPatch.mockResolvedValueOnce(updated);

    renderDetailPage("cs-1");

    await waitFor(() => expect(mockGet).toHaveBeenCalled());

    const removeBtn = screen.getByLabelText("Remove Custom.A");
    await userEvent.click(removeBtn);

    await waitFor(() => expect(mockPatch).toHaveBeenCalledWith("cs-1", ["Custom.B"]));
    expect(screen.queryByText("Custom.A")).not.toBeInTheDocument();
  });
});
