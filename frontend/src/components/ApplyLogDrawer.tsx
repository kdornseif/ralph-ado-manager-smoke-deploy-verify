import { useEffect, useRef, useState } from "react";
import { getApplyLog } from "../api/changeSets";

const POLL_INTERVAL_MS = 2000;

interface ApplyLogDrawerProps {
  changeSetId: string;
  applyStatus: string;
  open: boolean;
  onClose: () => void;
}

export default function ApplyLogDrawer({
  changeSetId,
  applyStatus,
  open,
  onClose,
}: ApplyLogDrawerProps) {
  const [logText, setLogText] = useState<string>("");
  const [fetchError, setFetchError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const prevStatusRef = useRef<string>(applyStatus);

  function clearPolling() {
    if (intervalRef.current !== null) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }

  async function fetchLog() {
    try {
      const data = await getApplyLog(changeSetId);
      setLogText(data.combined_log);
      setFetchError(null);
    } catch (err) {
      setFetchError(err instanceof Error ? err.message : "Failed to fetch apply log.");
    }
  }

  useEffect(() => {
    if (!open) {
      clearPolling();
      return;
    }

    // Always do an immediate fetch when the drawer opens.
    void fetchLog();

    if (applyStatus === "running") {
      intervalRef.current = setInterval(() => {
        void fetchLog();
      }, POLL_INTERVAL_MS);
    }

    return () => {
      clearPolling();
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, changeSetId]);

  // When apply_status transitions away from "running", stop polling and do
  // one final fetch to capture the completed log.
  useEffect(() => {
    const prev = prevStatusRef.current;
    prevStatusRef.current = applyStatus;

    if (!open) return;

    if (applyStatus === "running" && intervalRef.current === null) {
      // Status became "running" while drawer is open -- start polling.
      intervalRef.current = setInterval(() => {
        void fetchLog();
      }, POLL_INTERVAL_MS);
    } else if (prev === "running" && applyStatus !== "running") {
      // Transitioned out of "running" -- stop polling and do a final fetch.
      clearPolling();
      void fetchLog();
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applyStatus, open]);

  if (!open) return null;

  const displayText = logText.trim() || null;

  return (
    <div style={overlayStyle} role="dialog" aria-modal="true" aria-label="Apply Log">
      <div style={drawerStyle}>
        <div style={headerStyle}>
          <span style={{ fontWeight: 700, fontSize: "0.95rem" }}>Apply Log</span>
          <button
            onClick={onClose}
            aria-label="Close apply log"
            style={closeBtnStyle}
          >
            &times;
          </button>
        </div>

        {fetchError && (
          <div style={errorBannerStyle}>
            <strong>Error:</strong> {fetchError}
          </div>
        )}

        {applyStatus === "running" && (
          <div style={runningBannerStyle}>
            Polling for updates every {POLL_INTERVAL_MS / 1000}s...
          </div>
        )}

        <div style={logScrollStyle}>
          <pre style={logPreStyle}>
            {displayText ?? "No apply log available."}
          </pre>
        </div>
      </div>
    </div>
  );
}

const overlayStyle: React.CSSProperties = {
  position: "fixed",
  inset: 0,
  background: "rgba(0,0,0,0.45)",
  display: "flex",
  alignItems: "flex-end",
  justifyContent: "center",
  zIndex: 1000,
};

const drawerStyle: React.CSSProperties = {
  background: "#1e1e1e",
  color: "#d4d4d4",
  width: "100%",
  maxWidth: 860,
  maxHeight: "60vh",
  borderRadius: "8px 8px 0 0",
  display: "flex",
  flexDirection: "column",
  boxShadow: "0 -4px 24px rgba(0,0,0,0.5)",
};

const headerStyle: React.CSSProperties = {
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  padding: "0.6rem 1rem",
  borderBottom: "1px solid #444",
  background: "#2d2d2d",
  borderRadius: "8px 8px 0 0",
  flexShrink: 0,
};

const closeBtnStyle: React.CSSProperties = {
  background: "none",
  border: "none",
  color: "#d4d4d4",
  fontSize: "1.4rem",
  cursor: "pointer",
  lineHeight: 1,
  padding: "0 0.25rem",
};

const runningBannerStyle: React.CSSProperties = {
  padding: "0.3rem 1rem",
  background: "#003a70",
  color: "#9ecbff",
  fontSize: "0.8rem",
  flexShrink: 0,
};

const errorBannerStyle: React.CSSProperties = {
  padding: "0.4rem 1rem",
  background: "#5c1010",
  color: "#f8c8c8",
  fontSize: "0.82rem",
  flexShrink: 0,
};

const logScrollStyle: React.CSSProperties = {
  flex: 1,
  overflowY: "auto",
  padding: "0.75rem 1rem",
};

const logPreStyle: React.CSSProperties = {
  margin: 0,
  fontFamily: "monospace",
  fontSize: "0.82rem",
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
  color: "#d4d4d4",
};
