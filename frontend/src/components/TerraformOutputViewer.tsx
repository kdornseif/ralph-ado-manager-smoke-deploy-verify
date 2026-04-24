import { useEffect, useRef, useState } from "react";
import { getTerraformOutputJson } from "../api/changeSets";

interface TerraformOutputViewerProps {
  changeSetId: string;
  applyStatus: string;
}

export default function TerraformOutputViewer({
  changeSetId,
  applyStatus,
}: TerraformOutputViewerProps) {
  const [expanded, setExpanded] = useState(false);
  const [outputJson, setOutputJson] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const hasFetchedRef = useRef(false);

  async function fetchOutput() {
    setLoading(true);
    setFetchError(null);
    try {
      const parsed = await getTerraformOutputJson(changeSetId);
      if (parsed !== null) {
        setOutputJson(parsed);
      } else {
        setFetchError("No Terraform output available.");
      }
    } catch (err) {
      setFetchError(err instanceof Error ? err.message : "Failed to fetch Terraform output.");
    } finally {
      setLoading(false);
    }
  }

  // Auto-fetch once when apply_status becomes "succeeded".
  useEffect(() => {
    if (applyStatus === "succeeded" && !hasFetchedRef.current) {
      hasFetchedRef.current = true;
      void fetchOutput();
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applyStatus]);

  function handleToggle() {
    if (!expanded && outputJson === null && !loading && fetchError === null) {
      // Lazy fetch on first expand if not yet loaded.
      void fetchOutput();
    }
    setExpanded((prev) => !prev);
  }

  const displayJson =
    outputJson !== null ? JSON.stringify(outputJson, null, 2) : null;

  return (
    <div data-testid="terraform-output-viewer" style={containerStyle}>
      <button
        data-testid="terraform-output-toggle"
        onClick={handleToggle}
        style={toggleBtnStyle}
        aria-expanded={expanded}
      >
        <span style={{ marginRight: "0.4rem" }}>{expanded ? "^" : "v"}</span>
        Terraform Output
        {applyStatus === "succeeded" && outputJson !== null && (
          <span style={successIndicatorStyle}>ready</span>
        )}
      </button>

      {expanded && (
        <div style={panelStyle}>
          {loading && (
            <p style={loadingStyle}>Loading Terraform output...</p>
          )}

          {fetchError && !loading && (
            <div style={errorBannerStyle}>
              <strong>Error:</strong> {fetchError}
            </div>
          )}

          {!loading && !fetchError && displayJson !== null && (
            <pre data-testid="terraform-output-content" style={preStyle}>
              {displayJson}
            </pre>
          )}

          {!loading && !fetchError && displayJson === null && (
            <p style={emptyStyle}>No Terraform output available.</p>
          )}
        </div>
      )}
    </div>
  );
}

const containerStyle: React.CSSProperties = {
  marginTop: "0.75rem",
  border: "1px solid #444",
  borderRadius: 6,
  overflow: "hidden",
};

const toggleBtnStyle: React.CSSProperties = {
  width: "100%",
  textAlign: "left",
  background: "#2d2d2d",
  color: "#d4d4d4",
  border: "none",
  cursor: "pointer",
  padding: "0.5rem 1rem",
  fontWeight: 600,
  fontSize: "0.9rem",
  display: "flex",
  alignItems: "center",
};

const successIndicatorStyle: React.CSSProperties = {
  marginLeft: "auto",
  fontSize: "0.75rem",
  background: "#dff6dd",
  color: "#107c10",
  padding: "1px 6px",
  borderRadius: 10,
  fontWeight: 600,
};

const panelStyle: React.CSSProperties = {
  background: "#1e1e1e",
  color: "#d4d4d4",
  maxHeight: "40vh",
  overflowY: "auto",
};

const preStyle: React.CSSProperties = {
  margin: 0,
  padding: "0.75rem 1rem",
  fontFamily: "monospace",
  fontSize: "0.82rem",
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
  color: "#d4d4d4",
  overflowX: "auto",
};

const loadingStyle: React.CSSProperties = {
  color: "#9ecbff",
  padding: "0.5rem 1rem",
  margin: 0,
  fontSize: "0.85rem",
};

const emptyStyle: React.CSSProperties = {
  color: "#888",
  padding: "0.5rem 1rem",
  margin: 0,
  fontSize: "0.85rem",
};

const errorBannerStyle: React.CSSProperties = {
  padding: "0.4rem 1rem",
  background: "#5c1010",
  color: "#f8c8c8",
  fontSize: "0.82rem",
};
