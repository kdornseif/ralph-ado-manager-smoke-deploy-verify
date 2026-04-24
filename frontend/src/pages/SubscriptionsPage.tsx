import { useEffect, useRef, useState } from "react";
import {
  createSubscription,
  deleteSubscription,
  listSubscriptions,
} from "../api/subscriptions";
import type { Subscription } from "../types";

const STORAGE_KEY = "sub_subscriber";

const inputStyle: React.CSSProperties = {
  padding: "0.4rem 0.6rem",
  border: "1px solid #ccc",
  borderRadius: 4,
  fontSize: "0.95rem",
};

const monoInputStyle: React.CSSProperties = {
  ...inputStyle,
  fontFamily: "monospace",
  flex: "1 1 200px",
  maxWidth: 320,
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

const btnDangerStyle: React.CSSProperties = {
  padding: "0.25rem 0.7rem",
  background: "#d92626",
  color: "#fff",
  border: "none",
  borderRadius: 4,
  cursor: "pointer",
  fontSize: "0.85rem",
};

const btnDangerDisabledStyle: React.CSSProperties = {
  ...btnDangerStyle,
  background: "#e8a0a0",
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
  verticalAlign: "middle",
};

export default function SubscriptionsPage() {
  const [subscriber, setSubscriber] = useState<string>(
    () => localStorage.getItem(STORAGE_KEY) ?? "",
  );
  const [subscriptions, setSubscriptions] = useState<Subscription[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);

  const [newPrefix, setNewPrefix] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const [deletingId, setDeletingId] = useState<number | null>(null);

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
    listSubscriptions(trimmed)
      .then((data) => {
        setSubscriptions(data);
        setLoading(false);
        localStorage.setItem(STORAGE_KEY, trimmed);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to load subscriptions.";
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

  function handleAdd() {
    const trimmedEmail = subscriber.trim();
    const trimmedPrefix = newPrefix.trim();
    if (!trimmedEmail) {
      setInputError("Please enter a subscriber email first.");
      return;
    }
    if (!trimmedPrefix) {
      setAddError("Please enter an artifact prefix.");
      return;
    }
    setAddError(null);
    setAdding(true);
    createSubscription({ subscriber: trimmedEmail, artifact_prefix: trimmedPrefix })
      .then(() => {
        setNewPrefix("");
        return listSubscriptions(trimmedEmail);
      })
      .then((data) => {
        setSubscriptions(data);
        setAdding(false);
        localStorage.setItem(STORAGE_KEY, trimmedEmail);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to add subscription.";
        if (msg.includes("already") || msg.includes("409")) {
          setAddError("Already subscribed to this prefix.");
        } else {
          setAddError(msg);
        }
        setAdding(false);
      });
  }

  function handleDelete(id: number) {
    setDeletingId(id);
    deleteSubscription(id)
      .then(() => listSubscriptions(subscriber.trim()))
      .then((data) => {
        setSubscriptions(data);
        setDeletingId(null);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to remove subscription.";
        setError(msg);
        setDeletingId(null);
      });
  }

  return (
    <div style={{ maxWidth: 700 }}>
      <h2 style={{ marginTop: 0 }}>Subscriptions</h2>
      <p style={{ color: "#555", fontSize: "0.92rem", marginBottom: "1.25rem" }}>
        Subscribe to artifact-prefix areas to receive notifications when matching change sets
        transition to <strong>proposed</strong>.
      </p>

      <div
        style={{
          display: "flex",
          gap: "0.5rem",
          marginBottom: "1.25rem",
          flexWrap: "wrap",
          alignItems: "center",
        }}
      >
        <label htmlFor="sub-subscriber" style={{ fontWeight: 500, whiteSpace: "nowrap" }}>
          Subscriber email
        </label>
        <input
          id="sub-subscriber"
          type="email"
          placeholder="you@example.com"
          value={subscriber}
          onChange={(e) => setSubscriber(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") doFetch(subscriber);
          }}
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
        <p role="alert" style={{ color: "#c00", margin: "0 0 1rem" }}>
          {inputError}
        </p>
      )}
      {error && (
        <p role="alert" style={{ color: "#c00", margin: "0 0 1rem" }}>
          {error}
        </p>
      )}

      {!loading && subscriptions !== null && (
        <>
          {subscriptions.length === 0 ? (
            <p style={{ color: "#666" }}>No subscriptions yet.</p>
          ) : (
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                fontSize: "0.9rem",
                marginBottom: "1.5rem",
              }}
            >
              <thead>
                <tr>
                  <th style={thStyle}>Artifact Prefix</th>
                  <th style={{ ...thStyle, width: 100 }}></th>
                </tr>
              </thead>
              <tbody>
                {subscriptions.map((s) => (
                  <tr key={s.id}>
                    <td style={{ ...tdStyle, fontFamily: "monospace" }}>{s.artifact_prefix}</td>
                    <td style={tdStyle}>
                      <button
                        onClick={() => handleDelete(s.id)}
                        disabled={deletingId === s.id}
                        style={deletingId === s.id ? btnDangerDisabledStyle : btnDangerStyle}
                        aria-label={`Remove subscription to ${s.artifact_prefix}`}
                      >
                        {deletingId === s.id ? "Removing..." : "Remove"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <div style={{ borderTop: "1px solid #eee", paddingTop: "1.25rem" }}>
            <p style={{ fontWeight: 600, marginTop: 0, marginBottom: "0.6rem" }}>
              Add new subscription
            </p>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
              <label htmlFor="sub-prefix" style={{ whiteSpace: "nowrap", fontSize: "0.92rem" }}>
                Artifact prefix
              </label>
              <input
                id="sub-prefix"
                type="text"
                placeholder="Custom. or Scrum.Epic"
                value={newPrefix}
                onChange={(e) => setNewPrefix(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleAdd();
                }}
                style={monoInputStyle}
                aria-label="Artifact prefix"
              />
              <button
                onClick={handleAdd}
                disabled={adding}
                style={adding ? btnDisabledStyle : btnStyle}
              >
                {adding ? "Adding..." : "Add"}
              </button>
            </div>
            {addError && (
              <p role="alert" style={{ color: "#c00", margin: "0.5rem 0 0", fontSize: "0.9rem" }}>
                {addError}
              </p>
            )}
          </div>
        </>
      )}
    </div>
  );
}
