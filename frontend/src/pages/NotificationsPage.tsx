import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { listNotifications } from "../api/notifications";
import type { Notification } from "../types";

const STORAGE_KEY = "notif_subscriber";

const inputStyle: React.CSSProperties = {
  padding: "0.4rem 0.6rem",
  border: "1px solid #ccc",
  borderRadius: 4,
  fontSize: "0.95rem",
};

const btnStyle: React.CSSProperties = {
  padding: "0.4rem 1rem",
  background: "#0078d4",
  color: "#fff",
  border: "none",
  borderRadius: 4,
  cursor: "pointer",
  fontSize: "0.95rem",
};

const btnDisabledStyle: React.CSSProperties = {
  ...btnStyle,
  background: "#a0c4e8",
  cursor: "not-allowed",
};

const thStyle: React.CSSProperties = {
  textAlign: "left",
  padding: "0.5rem 0.75rem",
  borderBottom: "2px solid #ddd",
  whiteSpace: "nowrap",
};

const tdStyle: React.CSSProperties = {
  padding: "0.5rem 0.75rem",
  borderBottom: "1px solid #eee",
  verticalAlign: "top",
};

function formatTransition(oldStatus: string | null, newStatus: string | null): string {
  const from = oldStatus ?? "-";
  const to = newStatus ?? "-";
  return `${from} -> ${to}`;
}

export default function NotificationsPage() {
  const [subscriber, setSubscriber] = useState<string>(
    () => localStorage.getItem(STORAGE_KEY) ?? "",
  );
  const [notifications, setNotifications] = useState<Notification[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);
  const hasFetchedRef = useRef(false);

  function doFetch(email: string) {
    const trimmed = email.trim();
    if (!trimmed) {
      setInputError("Please enter a subscriber email before loading.");
      return;
    }
    setInputError(null);
    setLoading(true);
    setError(null);
    listNotifications(trimmed, 50)
      .then((data) => {
        setNotifications(data);
        setLoading(false);
        localStorage.setItem(STORAGE_KEY, trimmed);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to load notifications.";
        setError(msg);
        setLoading(false);
      });
  }

  useEffect(() => {
    if (!hasFetchedRef.current && subscriber.trim()) {
      hasFetchedRef.current = true;
      doFetch(subscriber);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div style={{ maxWidth: 900 }}>
      <h2 style={{ marginTop: 0 }}>Notifications</h2>

      <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1.25rem", flexWrap: "wrap", alignItems: "center" }}>
        <label htmlFor="notif-subscriber" style={{ fontWeight: 500, whiteSpace: "nowrap" }}>
          Subscriber email
        </label>
        <input
          id="notif-subscriber"
          type="email"
          placeholder="you@example.com"
          value={subscriber}
          onChange={(e) => setSubscriber(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") doFetch(subscriber); }}
          style={{ ...inputStyle, flex: "1 1 200px" }}
          aria-label="Subscriber email"
        />
        <button
          onClick={() => doFetch(subscriber)}
          disabled={loading}
          style={loading ? btnDisabledStyle : btnStyle}
        >
          {loading ? "Loading..." : "Load"}
        </button>
      </div>

      {inputError && (
        <p role="alert" style={{ color: "#c00", margin: "0 0 1rem" }}>{inputError}</p>
      )}
      {error && (
        <p role="alert" style={{ color: "#c00", margin: "0 0 1rem" }}>{error}</p>
      )}

      {!loading && notifications !== null && (
        notifications.length === 0 ? (
          <p style={{ color: "#666" }}>No notifications for this subscriber.</p>
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.9rem" }}>
            <thead>
              <tr>
                <th style={thStyle}>When</th>
                <th style={thStyle}>Change Set</th>
                <th style={thStyle}>Event</th>
                <th style={thStyle}>Transition</th>
              </tr>
            </thead>
            <tbody>
              {notifications.map((n) => (
                <tr key={n.id}>
                  <td style={{ ...tdStyle, whiteSpace: "nowrap" }}>
                    {new Date(n.created_at).toLocaleString()}
                  </td>
                  <td style={tdStyle}>
                    <Link to={`/change-sets/${n.change_set_id}`}>{n.change_set_title}</Link>
                  </td>
                  <td style={tdStyle}>{n.event_type}</td>
                  <td style={tdStyle}>{formatTransition(n.old_status, n.new_status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      )}
    </div>
  );
}
