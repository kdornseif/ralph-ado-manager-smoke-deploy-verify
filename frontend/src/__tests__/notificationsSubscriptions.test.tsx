/**
 * Frontend smoke tests for NotificationsPage and SubscriptionsPage.
 *
 * NotificationsPage:
 *  1. Load with no email shows validation error (listNotifications not called)
 *  2. Load happy path -- notification rows rendered with transition and link
 *  3. Load happy path -- empty state message shown
 *  4. Load API error -- error banner displayed
 *
 * SubscriptionsPage:
 *  5. Load with no email shows validation error (listSubscriptions not called)
 *  6. Load happy path -- subscription rows rendered with Remove buttons
 *  7. Load happy path -- empty state + Add section visible
 *  8. Add subscription happy path -- createSubscription called; new row appears
 *  9. Add subscription duplicate error -- alert shown
 * 10. Remove subscription -- deleteSubscription called; row disappears
 *
 * All API calls are intercepted via vi.mock; no live network calls.
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import NotificationsPage from "../pages/NotificationsPage";
import SubscriptionsPage from "../pages/SubscriptionsPage";
import type { Notification, Subscription } from "../types";

// ---------------------------------------------------------------------------
// Mock API modules
// ---------------------------------------------------------------------------

vi.mock("../api/notifications", () => ({
  listNotifications: vi.fn(),
}));

vi.mock("../api/subscriptions", () => ({
  createSubscription: vi.fn(),
  listSubscriptions: vi.fn(),
  deleteSubscription: vi.fn(),
}));

import * as notifApi from "../api/notifications";
import * as subApi from "../api/subscriptions";

const mockListNotifications = vi.mocked(notifApi.listNotifications);
const mockListSubscriptions = vi.mocked(subApi.listSubscriptions);
const mockCreateSubscription = vi.mocked(subApi.createSubscription);
const mockDeleteSubscription = vi.mocked(subApi.deleteSubscription);

// ---------------------------------------------------------------------------
// Test fixtures
// ---------------------------------------------------------------------------

const NOTIF_1: Notification = {
  id: 1,
  subscriber: "alice@example.com",
  change_set_id: "cs-abc",
  change_set_title: "Add Story Points field",
  event_type: "status_changed",
  old_status: "proposed",
  new_status: "approved",
  created_at: "2026-04-01T10:00:00.000Z",
};

const NOTIF_2: Notification = {
  id: 2,
  subscriber: "alice@example.com",
  change_set_id: "cs-def",
  change_set_title: "Rename Epic field",
  event_type: "status_changed",
  old_status: "approved",
  new_status: "applied",
  created_at: "2026-04-02T12:00:00.000Z",
};

const SUB_1: Subscription = {
  id: 10,
  subscriber: "alice@example.com",
  artifact_prefix: "Custom.",
  created_at: "2026-04-01T08:00:00.000Z",
};

const SUB_2: Subscription = {
  id: 11,
  subscriber: "alice@example.com",
  artifact_prefix: "Scrum.Epic",
  created_at: "2026-04-01T09:00:00.000Z",
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function renderNotifications() {
  return render(
    <MemoryRouter>
      <NotificationsPage />
    </MemoryRouter>,
  );
}

function renderSubscriptions() {
  return render(
    <MemoryRouter>
      <SubscriptionsPage />
    </MemoryRouter>,
  );
}

// ---------------------------------------------------------------------------
// NotificationsPage tests
// ---------------------------------------------------------------------------

describe("NotificationsPage -- load with no email", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("shows validation error and does not call listNotifications", async () => {
    const user = userEvent.setup();
    renderNotifications();
    await user.click(screen.getByRole("button", { name: /load/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/enter a subscriber/i);
    });
    expect(mockListNotifications).not.toHaveBeenCalled();
  });
});

describe("NotificationsPage -- load happy path with rows", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("renders notification rows with transition and change set links", async () => {
    mockListNotifications.mockResolvedValue([NOTIF_1, NOTIF_2]);
    const user = userEvent.setup();
    renderNotifications();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /load/i }));
    await waitFor(() => {
      expect(screen.getByText("Add Story Points field")).toBeInTheDocument();
    });
    expect(screen.getByText("Rename Epic field")).toBeInTheDocument();
    expect(screen.getByText("proposed -> approved")).toBeInTheDocument();
    expect(screen.getByText("approved -> applied")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Add Story Points field" });
    expect(link).toHaveAttribute("href", "/change-sets/cs-abc");
  });
});

describe("NotificationsPage -- load happy path empty state", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("shows no-notifications message when list is empty", async () => {
    mockListNotifications.mockResolvedValue([]);
    const user = userEvent.setup();
    renderNotifications();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /load/i }));
    await waitFor(() => {
      expect(screen.getByText(/no notifications for this subscriber/i)).toBeInTheDocument();
    });
  });
});

describe("NotificationsPage -- load API error", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("displays error banner when listNotifications rejects", async () => {
    mockListNotifications.mockRejectedValue(new Error("Network error"));
    const user = userEvent.setup();
    renderNotifications();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /load/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/network error/i);
    });
  });
});

// ---------------------------------------------------------------------------
// SubscriptionsPage tests
// ---------------------------------------------------------------------------

describe("SubscriptionsPage -- load with no email", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("shows validation error and does not call listSubscriptions", async () => {
    const user = userEvent.setup();
    renderSubscriptions();
    await user.click(screen.getByRole("button", { name: /^load$/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/enter a subscriber/i);
    });
    expect(mockListSubscriptions).not.toHaveBeenCalled();
  });
});

describe("SubscriptionsPage -- load happy path with rows", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("renders subscription rows with Remove buttons", async () => {
    mockListSubscriptions.mockResolvedValue([SUB_1, SUB_2]);
    const user = userEvent.setup();
    renderSubscriptions();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /^load$/i }));
    await waitFor(() => {
      expect(screen.getByText("Custom.")).toBeInTheDocument();
    });
    expect(screen.getByText("Scrum.Epic")).toBeInTheDocument();
    const removeButtons = screen.getAllByRole("button", { name: /remove/i });
    expect(removeButtons).toHaveLength(2);
  });
});

describe("SubscriptionsPage -- load happy path empty state", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("shows empty message and Add section when list is empty", async () => {
    mockListSubscriptions.mockResolvedValue([]);
    const user = userEvent.setup();
    renderSubscriptions();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /^load$/i }));
    await waitFor(() => {
      expect(screen.getByText(/no subscriptions yet/i)).toBeInTheDocument();
    });
    expect(screen.getByLabelText(/artifact prefix/i)).toBeInTheDocument();
  });
});

describe("SubscriptionsPage -- add subscription happy path", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("calls createSubscription and refreshes the list", async () => {
    mockListSubscriptions
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([SUB_1]);
    mockCreateSubscription.mockResolvedValue(SUB_1);
    const user = userEvent.setup();
    renderSubscriptions();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /^load$/i }));
    await waitFor(() => screen.getByText(/no subscriptions yet/i));
    await user.type(screen.getByLabelText(/artifact prefix/i), "Custom.");
    await user.click(screen.getByRole("button", { name: /^add$/i }));
    await waitFor(() => {
      expect(screen.getByText("Custom.")).toBeInTheDocument();
    });
    expect(mockCreateSubscription).toHaveBeenCalledWith({
      subscriber: "alice@example.com",
      artifact_prefix: "Custom.",
    });
  });
});

describe("SubscriptionsPage -- add subscription duplicate error", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("shows duplicate error alert when createSubscription rejects with 'already'", async () => {
    mockListSubscriptions.mockResolvedValue([]);
    mockCreateSubscription.mockRejectedValue(new Error("already exists"));
    const user = userEvent.setup();
    renderSubscriptions();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /^load$/i }));
    await waitFor(() => screen.getByText(/no subscriptions yet/i));
    await user.type(screen.getByLabelText(/artifact prefix/i), "Custom.");
    await user.click(screen.getByRole("button", { name: /^add$/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/already subscribed/i);
    });
  });
});

describe("SubscriptionsPage -- remove subscription", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("calls deleteSubscription and removes the row", async () => {
    mockListSubscriptions
      .mockResolvedValueOnce([SUB_1])
      .mockResolvedValueOnce([]);
    mockDeleteSubscription.mockResolvedValue(undefined);
    const user = userEvent.setup();
    renderSubscriptions();
    await user.type(screen.getByLabelText(/subscriber email/i), "alice@example.com");
    await user.click(screen.getByRole("button", { name: /^load$/i }));
    await waitFor(() => screen.getByText("Custom."));
    await user.click(screen.getByRole("button", { name: /remove subscription to Custom\./i }));
    await waitFor(() => {
      expect(screen.getByText(/no subscriptions yet/i)).toBeInTheDocument();
    });
    expect(mockDeleteSubscription).toHaveBeenCalledWith(SUB_1.id);
  });
});
