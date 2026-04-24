import { useEffect, useRef, useState } from "react";
import { testAdoConnection } from "../api/ado";
import type { OrgInfo } from "../types";

const LS_ORG_URL = "ado_org_url";
const LS_PAT = "ado_pat";

type ConnectionState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "success"; info: OrgInfo }
  | { kind: "error"; message: string };

export default function SettingsPage() {
  const [orgUrl, setOrgUrl] = useState("");
  const [pat, setPat] = useState("");
  const [saved, setSaved] = useState(false);
  const [conn, setConn] = useState<ConnectionState>({ kind: "idle" });
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    setOrgUrl(localStorage.getItem(LS_ORG_URL) ?? "");
    setPat(localStorage.getItem(LS_PAT) ?? "");
  }, []);

  function handleSave() {
    localStorage.setItem(LS_ORG_URL, orgUrl);
    localStorage.setItem(LS_PAT, pat);
    setSaved(true);
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => setSaved(false), 2500);
  }

  async function handleTestConnection() {
    setConn({ kind: "loading" });
    try {
      const info = await testAdoConnection(orgUrl, pat);
      setConn({ kind: "success", info });
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Unknown error occurred.";
      setConn({ kind: "error", message });
    }
  }

  const isTesting = conn.kind === "loading";

  return (
    <div style={{ maxWidth: 560 }}>
      <h2>ADO Connection Settings</h2>
      <p style={{ color: "#555", marginBottom: "1.5rem" }}>
        Enter your Azure DevOps organization URL and a Personal Access Token.
        Credentials are stored in your browser only and never sent to the server
        except when you click Test Connection.
      </p>

      <div style={{ marginBottom: "1rem" }}>
        <label htmlFor="org-url" style={labelStyle}>
          Organization URL
        </label>
        <input
          id="org-url"
          type="url"
          placeholder="https://dev.azure.com/your-org"
          value={orgUrl}
          onChange={(e) => setOrgUrl(e.target.value)}
          style={inputStyle}
        />
      </div>

      <div style={{ marginBottom: "1.5rem" }}>
        <label htmlFor="pat" style={labelStyle}>
          Personal Access Token
        </label>
        <input
          id="pat"
          type="password"
          placeholder="PAT (stored in localStorage)"
          value={pat}
          onChange={(e) => setPat(e.target.value)}
          style={inputStyle}
        />
      </div>

      <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
        <button onClick={handleSave} style={btnPrimaryStyle}>
          Save
        </button>
        <button
          onClick={handleTestConnection}
          disabled={isTesting || !orgUrl || !pat}
          style={isTesting ? btnDisabledStyle : btnSecondaryStyle}
        >
          {isTesting ? "Testing..." : "Test Connection"}
        </button>
        {saved && (
          <span style={{ color: "#107c10", fontSize: "0.9rem" }}>
            Settings saved.
          </span>
        )}
      </div>

      {conn.kind === "success" && (
        <div style={bannerSuccess}>
          <strong>Connected!</strong> Found{" "}
          {conn.info.projects.length} project
          {conn.info.projects.length !== 1 ? "s" : ""} and{" "}
          {conn.info.processes.length} process
          {conn.info.processes.length !== 1 ? "es" : ""}.
          {conn.info.projects.length > 0 && (
            <ul style={{ margin: "0.5rem 0 0 1.25rem", padding: 0 }}>
              {conn.info.projects.slice(0, 5).map((p) => (
                <li key={p.id}>{p.name}</li>
              ))}
              {conn.info.projects.length > 5 && (
                <li>...and {conn.info.projects.length - 5} more</li>
              )}
            </ul>
          )}
        </div>
      )}

      {conn.kind === "error" && (
        <div style={bannerError}>
          <strong>Connection failed:</strong> {conn.message}
        </div>
      )}
    </div>
  );
}

const labelStyle: React.CSSProperties = {
  display: "block",
  fontWeight: 600,
  marginBottom: "0.35rem",
  fontSize: "0.9rem",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: "0.5rem 0.75rem",
  fontSize: "0.95rem",
  border: "1px solid #ccc",
  borderRadius: 4,
  boxSizing: "border-box",
};

const btnBase: React.CSSProperties = {
  padding: "0.5rem 1.25rem",
  fontSize: "0.9rem",
  borderRadius: 4,
  border: "none",
  cursor: "pointer",
  fontWeight: 600,
};

const btnPrimaryStyle: React.CSSProperties = {
  ...btnBase,
  background: "#0078d4",
  color: "#fff",
};

const btnSecondaryStyle: React.CSSProperties = {
  ...btnBase,
  background: "#e1ecf4",
  color: "#0057a8",
  border: "1px solid #0078d4",
};

const btnDisabledStyle: React.CSSProperties = {
  ...btnBase,
  background: "#e5e5e5",
  color: "#888",
  cursor: "not-allowed",
};

const bannerBase: React.CSSProperties = {
  marginTop: "1.25rem",
  padding: "0.85rem 1rem",
  borderRadius: 4,
  fontSize: "0.9rem",
};

const bannerSuccess: React.CSSProperties = {
  ...bannerBase,
  background: "#dff6dd",
  color: "#1a4f1a",
  border: "1px solid #82c882",
};

const bannerError: React.CSSProperties = {
  ...bannerBase,
  background: "#fde7e9",
  color: "#6e0e0e",
  border: "1px solid #e8a0a5",
};
