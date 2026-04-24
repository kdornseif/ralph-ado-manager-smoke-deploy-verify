/**
 * Frontend tests for Terraform Apply, Drift Detection, and Import UI actions
 * on ChangeSetDetailPage.
 *
 * Covers:
 * 1. Button visibility for approved status (Terraform Apply, Check Drift, Run Import)
 * 2. Button absence for proposed status (those buttons are not rendered)
 * 3. Terraform Apply -- happy path: API called, success badge rendered
 * 4. Terraform Apply -- loading state: loading indicator shown
 * 5. Terraform Apply -- error path: error banner shown
 * 6. Drift check -- no drift: "No drift detected" message shown
 * 7. Drift check -- drift present: drift table with resource and action shown
 * 8. Drift check -- error path: error banner shown
 * 9. Run Import -- happy path: API called, success badge and output shown
 * 10. Run Import -- error path: error banner shown
 * 11. Button visibility for applied status (Check Drift, Run Import present; Terraform Apply absent)
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ChangeSetDetailPage from "../pages/ChangeSetDetailPage";
import type {
  ChangeSet,
  TerraformApplyResult,
  TerraformDriftResult,
  TerraformImportResult,
} from "../types";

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
  patchAffectedArtifacts: vi.fn(),
  runTerraformApply: vi.fn(),
  runTerraformDrift: vi.fn(),
  runTerraformImport: vi.fn(),
}));

import * as api from "../api/changeSets";

const mockGetChangeSet = vi.mocked(api.getChangeSet);
const mockGetInterestedParties = vi.mocked(api.getInterestedParties);
const mockRunTerraformApply = vi.mocked(api.runTerraformApply);
const mockRunTerraformDrift = vi.mocked(api.runTerraformDrift);
const mockRunTerraformImport = vi.mocked(api.runTerraformImport);

// ---------------------------------------------------------------------------
// Test fixtures
// ---------------------------------------------------------------------------

const BASE_CS: ChangeSet = {
  id: "cs-tf-001",
  title: "Add Story Points field",
  description: "Adds a Story Points field to the Scrum process.",
  entry_point: "prompt",
  requested_by: "tester",
  change_payload: { action: "create_field", field: { referenceName: "Custom.StoryPoints" } },
  affected_artifacts: ["Custom.StoryPoints"],
  status: "proposed",
  iac_pr_url: null,
  target_environment: "sandbox",
  created_at: "2026-04-24T00:00:00.000Z",
  updated_at: "2026-04-24T00:00:00.000Z",
};

const APPROVED_CS: ChangeSet = { ...BASE_CS, status: "approved" };
const APPLIED_CS: ChangeSet = { ...BASE_CS, status: "applied" };

const TF_APPLY_SUCCESS: TerraformApplyResult = {
  success: true,
  apply_output: "Apply complete! Resources: 1 added.",
  error: null,
};

const TF_APPLY_FAILURE: TerraformApplyResult = {
  success: false,
  apply_output: "",
  error: "state lock conflict",
};

const DRIFT_NO_DRIFT: TerraformDriftResult = {
  success: true,
  has_drift: false,
  resources: [],
  error: null,
};

const DRIFT_WITH_DRIFT: TerraformDriftResult = {
  success: true,
  has_drift: true,
  resources: [{ address: "azuredevops_workitemtype.my_wit", action: "update" }],
  error: null,
};

const DRIFT_ERROR: TerraformDriftResult = {
  success: false,
  has_drift: false,
  resources: [],
  error: "terraform not available",
};

const IMPORT_SUCCESS: TerraformImportResult = {
  success: true,
  import_output: "Import successful! The resource has been imported.",
  error: null,
};

const IMPORT_FAILURE: TerraformImportResult = {
  success: false,
  import_output: "",
  error: "resource not found in remote",
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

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

beforeEach(() => {
  mockGetInterestedParties.mockResolvedValue({ subscribers: [] });
});

// ---------------------------------------------------------------------------
// Test 1: Button visibility for approved status
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- terraform action buttons (approved)", () => {
  it("renders Terraform Apply, Check Drift, and Run Import buttons for approved status", async () => {
    mockGetChangeSet.mockResolvedValueOnce(APPROVED_CS);

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /terraform apply/i })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /check drift/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /run import/i })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 2: Buttons absent for proposed status
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- terraform action buttons (proposed)", () => {
  it("does not render Terraform Apply, Check Drift, or Run Import for proposed status", async () => {
    mockGetChangeSet.mockResolvedValueOnce(BASE_CS);

    renderDetail(BASE_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /approve/i })).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /terraform apply/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /check drift/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /run import/i })).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 3: Terraform Apply -- happy path
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Terraform Apply happy path", () => {
  it("calls runTerraformApply with the correct ID and shows success badge", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformApply.mockResolvedValueOnce(TF_APPLY_SUCCESS);

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /terraform apply/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /terraform apply/i }));

    await waitFor(() => {
      expect(mockRunTerraformApply).toHaveBeenCalledOnce();
    });
    expect(mockRunTerraformApply).toHaveBeenCalledWith(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByText("Success")).toBeInTheDocument();
    });
    expect(screen.getByText(/apply complete/i)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 4: Terraform Apply -- loading state
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Terraform Apply loading state", () => {
  it("shows running indicator while terraform apply is in flight", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    // Never resolves so we can observe the loading state
    mockRunTerraformApply.mockReturnValueOnce(new Promise(() => {}));

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /terraform apply/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /terraform apply/i }));

    await waitFor(() => {
      expect(screen.getByText(/running terraform apply/i)).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 5: Terraform Apply -- error path
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Terraform Apply error path", () => {
  it("shows apply error banner when runTerraformApply rejects", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformApply.mockRejectedValueOnce(new Error("terraform binary not found"));

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /terraform apply/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /terraform apply/i }));

    await waitFor(() => {
      expect(screen.getByText(/terraform binary not found/i)).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 6: Drift check -- no drift
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Drift check no drift", () => {
  it("shows no-drift message when runTerraformDrift returns has_drift false", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformDrift.mockResolvedValueOnce(DRIFT_NO_DRIFT);

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /check drift/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /check drift/i }));

    await waitFor(() => {
      expect(mockRunTerraformDrift).toHaveBeenCalledOnce();
    });
    expect(mockRunTerraformDrift).toHaveBeenCalledWith(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByText(/no drift detected/i)).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 7: Drift check -- drift present
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Drift check drift present", () => {
  it("shows drift table with resource address and action when has_drift is true", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformDrift.mockResolvedValueOnce(DRIFT_WITH_DRIFT);

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /check drift/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /check drift/i }));

    await waitFor(() => {
      expect(screen.getByText(/drift detected/i)).toBeInTheDocument();
    });
    expect(screen.getByText("azuredevops_workitemtype.my_wit")).toBeInTheDocument();
    expect(screen.getByText("update")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 8: Drift check -- error path
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Drift check error path", () => {
  it("shows drift check error banner when runTerraformDrift rejects", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformDrift.mockRejectedValueOnce(new Error("drift check failed: connection refused"));

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /check drift/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /check drift/i }));

    await waitFor(() => {
      expect(screen.getByText(/drift check failed: connection refused/i)).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 9: Run Import -- happy path
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Run Import happy path", () => {
  it("calls runTerraformImport with the correct ID and shows success badge", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformImport.mockResolvedValueOnce(IMPORT_SUCCESS);

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /run import/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /run import/i }));

    await waitFor(() => {
      expect(mockRunTerraformImport).toHaveBeenCalledOnce();
    });
    expect(mockRunTerraformImport).toHaveBeenCalledWith(APPROVED_CS.id);

    await waitFor(() => {
      // The detail page renders a Success/Failed badge for the import result
      const successBadges = screen.getAllByText("Success");
      expect(successBadges.length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/import successful/i)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Test 10: Run Import -- error path
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- Run Import error path", () => {
  it("shows import error banner when runTerraformImport rejects", async () => {
    mockGetChangeSet.mockResolvedValue(APPROVED_CS);
    mockRunTerraformImport.mockRejectedValueOnce(new Error("provider credentials not configured"));

    renderDetail(APPROVED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /run import/i })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /run import/i }));

    await waitFor(() => {
      expect(screen.getByText(/provider credentials not configured/i)).toBeInTheDocument();
    });
  });
});

// ---------------------------------------------------------------------------
// Test 11: Button visibility for applied status
// ---------------------------------------------------------------------------

describe("ChangeSetDetailPage -- terraform action buttons (applied)", () => {
  it("renders Check Drift and Run Import for applied status but not Terraform Apply", async () => {
    mockGetChangeSet.mockResolvedValue(APPLIED_CS);

    renderDetail(APPLIED_CS.id);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /check drift/i })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /run import/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /terraform apply/i })).not.toBeInTheDocument();
  });
});
