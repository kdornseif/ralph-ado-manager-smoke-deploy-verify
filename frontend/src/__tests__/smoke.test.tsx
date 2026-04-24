/**
 * Frontend smoke tests for the core change set UI flows.
 *
 * Covers:
 * 1. NewChangeSetPage: prompt -> draft display after generate
 * 2. NewChangeSetPage: "Save as Proposed" submits the draft and navigates away
 * 3. ChangeSetDetailPage: Approve button patches status to "approved"
 * 4. NewChangeSetPage: switching to From PR mode shows PR URL input
 * 5. NewChangeSetPage: Generate from PR calls generateProposalFromPr and shows draft
 * 6. NewChangeSetPage: Save as Proposed from PR draft uses entry_point "pr"
 * 7. ChangeSetDetailPage: "Preview IaC Plan" button visibility by status
 * 8. ChangeSetDetailPage: clicking "Preview IaC Plan" shows loading then plan output
 * 9. ChangeSetDetailPage: "Preview IaC Plan" shows error banner on rejection
 * 10. ChangeSetDetailPage: "Promote to Production" button renders only for applied status
 * 11. ChangeSetDetailPage: "Promote to Production" button is absent for non-applied statuses
 * 12. ChangeSetDetailPage: clicking "Promote to Production" calls promoteChangeSet and updates UI
 * 13. ChangeSetDetailPage: "Promote to Production" shows error banner on API failure
 *
 * All backend API calls are intercepted via vi.mock so no live server is needed.
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ChangeSetDetailPage from "../pages/ChangeSetDetailPage";
import NewChangeSetPage from "../pages/NewChangeSetPage";
import type { ChangeSet, ChangeSetCreate, TerraformPlanResult } from "../types";

// ---------------------------------------------------------------------------
// Mock the API module so no real fetch calls are made
// ---------------------------------------------------------------------------

vi.mock("../api/changeSets", () => ({
  generateProposal: vi.fn(),
  generateProposalFromPr: vi.fn(),
  createChangeSet: vi.fn(),
  listChangeSets: vi.fn(),
  getChangeSet: vi.fn(),
  updateChangeSetStatus: vi.fn(),
  applyChangeSet: vi.fn(),
  getTerraformPlan: vi.fn(),
  promoteChangeSet: vi.fn(),
  getInterestedParties: vi.fn(),
}));

// Pull the mocks out for easy per-test configuration
import * as api from "../api/changeSets";

const mockGenerate = vi.mocked(api.generateProposal);
const mockGenerateFromPr = vi.mocked(api.generateProposalFromPr);
const mockCreate = vi.mocked(api.createChangeSet);
const mockGet = vi.mocked(api.getChangeSet);
const mockUpdateStatus = vi.mocked(api.updateChangeSetStatus);
const mockGetTerraformPlan = vi.mocked(api.getTerraformPlan);
const mockPromote = vi.mocked(api.promoteChangeSet);
const mockGetInterestedParties = vi.mocked(api.getInterestedParties);

// ---------------------------------------------------------------------------
// Test data
// ---------------------------------------------------------------------------

const DRAFT: ChangeSetCreate = {
  title: "Add Story Points field to Bug WIT",
  description: "Adds a numeric Story Points field to the Bug work item type.",
  entry_point: "prompt",
  requested_by: "smoke-tester",
  change_payload: {
    action: "create_field",
    field: { referenceName: "Custom.StoryPoints", name: "Story Points" },
  },
};

const PR_DRAFT: ChangeSetCreate = {
  title: "Add Priority field from PR #42",
  description: "Derives a Priority field change set from the pull request diff.",
  entry_point: "pr",
  requested_by: "pr-author",
  change_payload: {
    action: "create_field",
    field: { referenceName: "Custom.Priority", name: "Priority" },
  },
};

const PROPOSED_CS: ChangeSet = {
  id: "cs-1234",
  title: DRAFT.title,
  description: DRAFT.description ?? null,
  entry_point: "prompt",
  requested_by: DRAFT.requested_by ?? null,
  change_payload: DRAFT.change_payload ?? null,
  affected_artifacts: null,
  status: "proposed",
  iac_pr_url: null,
  target_environment: "sandbox",
  created_at: "2026-04-22T00:00:00.000Z",
  updated_at: "2026-04-22T00:00:00.000Z",
};

const PR_PROPOSED_CS: ChangeSet = {
  id: "cs-5678",
  title: PR_DRAFT.title,
  description: PR_DRAFT.description ?? null,
  entry_point: "pr",
  requested_by: PR_DRAFT.requested_by ?? null,
  change_payload: PR_DRAFT.change_payload ?? null,
  affected_artifacts: null,
  status: "proposed",
  iac_pr_url: null,
  target_environment: "sandbox",
  created_at: "2026-04-22T00:00:00.000Z",
  updated_at: "2026-04-22T00:00:00.000Z",
};

const APPROVED_CS: ChangeSet = { ...PROPOSED_CS, status: "approved" };

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function renderNew() {
  return render(
    <MemoryRouter initialEntries={["/change-sets/new"]}>
      <Routes>
        <Route path="/change-sets/new" element={<NewChangeSetPage />} />
        <Route path="/change-sets/:id" element={<div data-testid="detail-page">Detail</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

function renderDetail(id: string) {
  return render(
    <MemoryRouter initialEntries={[`/change-sets/${id}`]}>
      <Routes>
        <Route path="/change-sets/:id" element={<ChangeSetDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

// Default: getInterestedParties resolves to empty list for all tests unless overridden.
// This prevents unhandled promise rejections when ChangeSetDetailPage renders
// a proposed/approved/applied/promoted change set and calls the endpoint.
beforeEach(() => {
  mockGetInterestedParties.mockResolvedValue({ subscribers: [] });
});

// ---------------------------------------------------------------------------
// Test 1: Draft fields are shown after generate
// ---------------------------------------------------------------------------

describe("NewChangeSetPage -- generate proposal", () => {
  it("displays draft title and description after a successful generate", async () => {
    mockGenerate.mockResolvedValueOnce(DRAFT);

    renderNew();

    const textarea = screen.getByPlaceholderText(/e\.g\./i);
    await userEvent.type(textarea, "Add a Story Points field");

    const generateBtn = screen.getByRole("button", { name: /generate proposal/i });
    await userEvent.click(generateBtn);

    await waitFor(() => {
      expect(screen.getByDisplayValue(DRAFT.title)).toBeInTheDocument();
    });

    expect(mockGenerate).toHaveBeenCalledOnce();
    expect(mockGenerate).toHaveBeenCalledWith("Add a Story Points field");

    // Description and payload should also be rendered
    expect(screen.getByDisplayValue(DRAFT.description!)).toBeInTheDocument();
    expect(screen.getByText(/save as proposed/i)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 2: Save as Proposed submits and navigates to detail
// ---------------------------------------------------------------------------

describe("NewChangeSetPage -- save as proposed", () => {
  it("calls createChangeSet and navigates to the detail page on success", async () => {
    mockGenerate.mockResolvedValueOnce(DRAFT);
    mockCreate.mockResolvedValueOnce(PROPOSED_CS);

    renderNew();

    // Generate the draft first
    const textarea = screen.getByPlaceholderText(/e\.g\./i);
    await userEvent.type(textarea, "Add a Story Points field");
    await userEvent.click(screen.getByRole("button", { name: /generate proposal/i }));
    await waitFor(() => screen.getByText(/save as proposed/i));

    // Click Save
    await userEvent.click(screen.getByRole("button", { name: /save as proposed/i }));

    await waitFor(() => {
      expect(mockCreate).toHaveBeenCalledOnce();
    });

    // After navigation the stub detail page should be visible
    await waitFor(() => {
      expect(screen.getByTestId("detail-page")).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 3: Approve button updates status badge
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- approve", () => {
  beforeEach(() => {
    // First load returns proposed; after approve, returns approved
    mockGet.mockResolvedValueOnce(PROPOSED_CS);
    mockUpdateStatus.mockResolvedValueOnce(APPROVED_CS);
  });

  it("calls updateChangeSetStatus and updates the badge to approved", async () => {
    renderDetail("cs-1234");

    // Wait for the change set to load
    await waitFor(() => {
      expect(screen.getByText(PROPOSED_CS.title)).toBeInTheDocument();
    });

    // Approve button should be present for a proposed change set
    const approveBtn = await screen.findByRole("button", { name: /approve/i });
    await userEvent.click(approveBtn);

    await waitFor(() => {
      expect(mockUpdateStatus).toHaveBeenCalledWith("cs-1234", "approved");
    });

    // The status badge / text should now show "approved"
    await waitFor(() => {
      expect(screen.getByText(/approved/i)).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 4: Switching to From PR mode shows PR URL input
// ---------------------------------------------------------------------------

describe("NewChangeSetPage -- from-PR mode switch", () => {
  it("shows the PR URL input and hides the prompt textarea after clicking From PR", async () => {
    renderNew();

    // Initially in prompt mode: textarea should be present
    expect(screen.getByPlaceholderText(/e\.g\./i)).toBeInTheDocument();

    // Click the "From PR" tab
    await userEvent.click(screen.getByRole("button", { name: "From PR" }));

    // PR URL input should now be visible
    expect(screen.getByPlaceholderText(/dev\.azure\.com/i)).toBeInTheDocument();

    // Prompt textarea should no longer be in the document
    expect(screen.queryByPlaceholderText(/e\.g\./i)).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 5: Generate from PR calls generateProposalFromPr and shows draft
// ---------------------------------------------------------------------------

describe("NewChangeSetPage -- generate from PR", () => {
  it("calls generateProposalFromPr with the PR URL and displays the draft", async () => {
    mockGenerateFromPr.mockResolvedValueOnce(PR_DRAFT);

    renderNew();

    // Switch to From PR mode
    await userEvent.click(screen.getByRole("button", { name: "From PR" }));

    // Enter the PR URL
    const prInput = screen.getByPlaceholderText(/dev\.azure\.com/i);
    const prUrl = "https://dev.azure.com/my-org/my-project/_git/my-repo/pullrequests/42";
    await userEvent.type(prInput, prUrl);

    // Click Generate from PR
    await userEvent.click(screen.getByRole("button", { name: /generate from pr/i }));

    // Wait for the draft title to appear
    await waitFor(() => {
      expect(screen.getByDisplayValue(PR_DRAFT.title)).toBeInTheDocument();
    });

    expect(mockGenerateFromPr).toHaveBeenCalledOnce();
    expect(mockGenerateFromPr).toHaveBeenCalledWith(prUrl);

    // Draft description and Save button should be rendered
    expect(screen.getByDisplayValue(PR_DRAFT.description!)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /save as proposed/i })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 6: Save as Proposed from PR draft sends entry_point "pr"
// ---------------------------------------------------------------------------

describe("NewChangeSetPage -- save from PR draft", () => {
  it("calls createChangeSet with entry_point 'pr' and navigates to detail", async () => {
    mockGenerateFromPr.mockResolvedValueOnce(PR_DRAFT);
    mockCreate.mockResolvedValueOnce(PR_PROPOSED_CS);
    mockUpdateStatus.mockResolvedValueOnce(PR_PROPOSED_CS);

    renderNew();

    // Switch to From PR mode and generate draft
    await userEvent.click(screen.getByRole("button", { name: "From PR" }));
    const prInput = screen.getByPlaceholderText(/dev\.azure\.com/i);
    await userEvent.type(prInput, "https://dev.azure.com/my-org/my-project/_git/my-repo/pullrequests/42");
    await userEvent.click(screen.getByRole("button", { name: /generate from pr/i }));

    // Wait for the draft to load
    await waitFor(() => screen.getByRole("button", { name: /save as proposed/i }));

    // Click Save
    await userEvent.click(screen.getByRole("button", { name: /save as proposed/i }));

    await waitFor(() => {
      expect(mockCreate).toHaveBeenCalledOnce();
    });

    // createChangeSet must have been called with entry_point "pr"
    const createArg = mockCreate.mock.calls[0][0] as ChangeSetCreate;
    expect(createArg.entry_point).toBe("pr");

    // After save and status patch, navigate to the detail stub
    await waitFor(() => {
      expect(screen.getByTestId("detail-page")).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test data for terraform plan tests
// ---------------------------------------------------------------------------

const APPROVED_CS_FOR_PLAN: ChangeSet = {
  id: "cs-9999",
  title: "Add Story Points field to Bug WIT",
  description: "Adds a numeric Story Points field to the Bug work item type.",
  entry_point: "prompt",
  requested_by: "plan-tester",
  change_payload: { action: "create_field" },
  affected_artifacts: null,
  status: "approved",
  iac_pr_url: null,
  target_environment: "sandbox",
  created_at: "2026-04-22T00:00:00.000Z",
  updated_at: "2026-04-22T00:00:00.000Z",
};

const PLAN_RESULT_WITH_CHANGES: TerraformPlanResult = {
  plan_output: "Plan: 1 to add, 0 to change, 0 to destroy.",
  success: true,
  has_changes: true,
  exit_code: 2,
};

const PLAN_RESULT_NO_CHANGES: TerraformPlanResult = {
  plan_output: "No changes. Infrastructure is up-to-date.",
  success: true,
  has_changes: false,
  exit_code: 0,
};

// ---------------------------------------------------------------------------
// Test 7: "Preview IaC Plan" button visibility by status
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Preview IaC Plan button visibility", () => {
  it("shows the Preview IaC Plan button for an approved change set", async () => {
    mockGet.mockResolvedValueOnce(APPROVED_CS_FOR_PLAN);

    renderDetail("cs-9999");

    await waitFor(() => {
      expect(screen.getByText(APPROVED_CS_FOR_PLAN.title)).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: /preview iac plan/i })).toBeInTheDocument();
  });

  it("does NOT show the Preview IaC Plan button for a proposed change set", async () => {
    const proposedCs: ChangeSet = { ...APPROVED_CS_FOR_PLAN, status: "proposed" };
    mockGet.mockResolvedValueOnce(proposedCs);

    renderDetail("cs-9999");

    await waitFor(() => {
      expect(screen.getByText(proposedCs.title)).toBeInTheDocument();
    });

    expect(screen.queryByRole("button", { name: /preview iac plan/i })).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 8: clicking "Preview IaC Plan" shows loading state then plan output
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- terraform plan happy path", () => {
  it("calls getTerraformPlan and renders plan output with has_changes summary", async () => {
    mockGet.mockResolvedValueOnce(APPROVED_CS_FOR_PLAN);
    mockGetTerraformPlan.mockResolvedValueOnce(PLAN_RESULT_WITH_CHANGES);

    renderDetail("cs-9999");

    await waitFor(() => {
      expect(screen.getByText(APPROVED_CS_FOR_PLAN.title)).toBeInTheDocument();
    });

    const planBtn = screen.getByRole("button", { name: /preview iac plan/i });
    await userEvent.click(planBtn);

    // getTerraformPlan must have been called with the correct ID
    await waitFor(() => {
      expect(mockGetTerraformPlan).toHaveBeenCalledOnce();
    });
    expect(mockGetTerraformPlan).toHaveBeenCalledWith("cs-9999");

    // Plan output section should appear with "changes detected" in the summary
    await waitFor(() => {
      expect(screen.getByText(/changes detected/i)).toBeInTheDocument();
    });

    // The plan output text should be rendered
    expect(screen.getByText(/Plan: 1 to add/)).toBeInTheDocument();

    // Exit code should be visible
    expect(screen.getByText(/exit code 2/i)).toBeInTheDocument();
  });

  it("renders a no-changes summary when has_changes is false", async () => {
    mockGet.mockResolvedValueOnce(APPROVED_CS_FOR_PLAN);
    mockGetTerraformPlan.mockResolvedValueOnce(PLAN_RESULT_NO_CHANGES);

    renderDetail("cs-9999");

    await waitFor(() => {
      expect(screen.getByText(APPROVED_CS_FOR_PLAN.title)).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /preview iac plan/i }));

    await waitFor(() => {
      expect(screen.getByText(/no infrastructure changes/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/No changes\. Infrastructure is up-to-date\./)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 9: error handling when getTerraformPlan rejects
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- terraform plan error path", () => {
  it("shows error banner when getTerraformPlan rejects", async () => {
    mockGet.mockResolvedValueOnce(APPROVED_CS_FOR_PLAN);
    mockGetTerraformPlan.mockRejectedValueOnce(new Error("terraform not found"));

    renderDetail("cs-9999");

    await waitFor(() => {
      expect(screen.getByText(APPROVED_CS_FOR_PLAN.title)).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /preview iac plan/i }));

    await waitFor(() => {
      expect(screen.getByText(/plan error:/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/terraform not found/i)).toBeInTheDocument();

    // No plan output details element should be rendered
    expect(screen.queryByText(/changes detected/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/no infrastructure changes/i)).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test data for promotion tests
// ---------------------------------------------------------------------------

const APPLIED_CS: ChangeSet = {
  id: "cs-applied",
  title: "Add Story Points field to Bug WIT",
  description: "Adds a numeric Story Points field to the Bug work item type.",
  entry_point: "prompt",
  requested_by: "promote-tester",
  change_payload: { action: "create_field" },
  affected_artifacts: null,
  status: "applied",
  iac_pr_url: null,
  target_environment: "sandbox",
  promoted_at: null,
  created_at: "2026-04-22T00:00:00.000Z",
  updated_at: "2026-04-22T01:00:00.000Z",
};

const PROMOTED_CS: ChangeSet = {
  ...APPLIED_CS,
  status: "promoted",
  promoted_at: "2026-04-24T06:00:00.000Z",
  updated_at: "2026-04-24T06:00:00.000Z",
};

// ---------------------------------------------------------------------------
// Test 10: "Promote to Production" button renders only for applied status
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Promote to Production button visibility", () => {
  it("shows Promote to Production button when status is applied", async () => {
    mockGet.mockResolvedValueOnce(APPLIED_CS);

    renderDetail("cs-applied");

    await waitFor(() => {
      expect(screen.getByText(APPLIED_CS.title)).toBeInTheDocument();
    });

    expect(
      screen.getByRole("button", { name: /promote to production/i }),
    ).toBeInTheDocument();
  });

  // ---------------------------------------------------------------------------
  // Test 11: "Promote to Production" button absent for non-applied statuses
  // ---------------------------------------------------------------------------

  it.each(["proposed", "approved", "promoted", "rejected"] as const)(
    "does NOT show Promote button when status is %s",
    async (status) => {
      const cs: ChangeSet = { ...APPLIED_CS, status };
      mockGet.mockResolvedValueOnce(cs);

      renderDetail("cs-applied");

      await waitFor(() => {
        expect(screen.getByText(APPLIED_CS.title)).toBeInTheDocument();
      });

      expect(
        screen.queryByRole("button", { name: /promote to production/i }),
      ).not.toBeInTheDocument();
    },
  );
});

// ---------------------------------------------------------------------------
// Test 12: clicking "Promote to Production" calls promoteChangeSet and updates UI
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- promote happy path", () => {
  it("calls promoteChangeSet with the correct id and reflects promoted status", async () => {
    mockGet.mockResolvedValueOnce(APPLIED_CS);
    mockPromote.mockResolvedValueOnce(PROMOTED_CS);

    renderDetail("cs-applied");

    await waitFor(() => {
      expect(screen.getByText(APPLIED_CS.title)).toBeInTheDocument();
    });

    const promoteBtn = screen.getByRole("button", { name: /promote to production/i });
    await userEvent.click(promoteBtn);

    await waitFor(() => {
      expect(mockPromote).toHaveBeenCalledOnce();
    });
    expect(mockPromote).toHaveBeenCalledWith("cs-applied");

    // Status badge should update to "promoted" after a successful call.
    // getAllByText is used because "promoted" appears in both the badge and the
    // "No actions available" fallback message rendered for non-actionable statuses.
    await waitFor(() => {
      expect(screen.getAllByText(/promoted/i).length).toBeGreaterThan(0);
    });
  });
});

// ---------------------------------------------------------------------------
// Test 13: "Promote to Production" shows error banner on API failure
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- promote error path", () => {
  it("shows error banner and preserves applied status when promoteChangeSet rejects", async () => {
    mockGet.mockResolvedValueOnce(APPLIED_CS);
    mockPromote.mockRejectedValueOnce(new Error("Production credentials missing"));

    renderDetail("cs-applied");

    await waitFor(() => {
      expect(screen.getByText(APPLIED_CS.title)).toBeInTheDocument();
    });

    await userEvent.click(
      screen.getByRole("button", { name: /promote to production/i }),
    );

    // Error banner must appear
    await waitFor(() => {
      expect(screen.getByText(/production credentials missing/i)).toBeInTheDocument();
    });

    // The Promote button being present proves the change set status is still "applied"
    // (the button only renders when status === "applied").
    expect(
      screen.getByRole("button", { name: /promote to production/i }),
    ).toBeInTheDocument();
  });
});
