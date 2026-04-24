import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { listChangeSets } from "../api/changeSets";
import StatusBadge from "../components/StatusBadge";
import type { ChangeSet, ChangeSetStatus } from "../types";

const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "All" },
  { value: "draft", label: "Draft" },
  { value: "proposed", label: "Proposed" },
  { value: "approved", label: "Approved" },
  { value: "applied", label: "Applied" },
  { value: "rejected", label: "Rejected" },
];

export default function ChangeCatalogPage() {
  const navigate = useNavigate();
  const [changeSets, setChangeSets] = useState<ChangeSet[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [entryPointFilter, setEntryPointFilter] = useState("");
  const [artifactFilter, setArtifactFilter] = useState("");
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  function fetchChangeSets(q: string, status: string, entryPoint: string, artifact: string) {
    setLoading(true);
    setError(null);
    listChangeSets({
      q: q.trim() || undefined,
      status: status || undefined,
      entry_point: entryPoint || undefined,
      artifact: artifact.trim() || undefined,
    })
      .then((data) => {
        setChangeSets(data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to load change sets.";
        setError(msg);
        setLoading(false);
      });
  }

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      fetchChangeSets(searchQuery, statusFilter, entryPointFilter, artifactFilter);
    }, 300);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [searchQuery, statusFilter, entryPointFilter, artifactFilter]);

  return (
    <div style={{ maxWidth: 900 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
        <h2 style={{ margin: 0 }}>Change Catalog</h2>
        <button
          onClick={() => navigate("/change-sets/new")}
          style={btnPrimaryStyle}
        >
          + New Change Set
        </button>
      </div>

      {/* Filters */}
      <div style={{ display: "flex", gap: "0.75rem", marginBottom: "1.25rem", flexWrap: "wrap" }}>
        <input
          type="search"
          placeholder="Search by title or description..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          style={{ ...inputStyle, flex: "1 1 200px" }}
          aria-label="Search change sets"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          style={{ ...inputStyle, flex: "0 0 auto", width: "auto" }}
          aria-label="Filter by status"
        >
          {STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <select
          value={entryPointFilter}
          onChange={(e) => setEntryPointFilter(e.target.value)}
          style={{ ...inputStyle, flex: "0 0 auto", width: "auto" }}
          aria-label="Filter by entry point"
        >
          <option value="">All Entry Points</option>
          <option value="prompt">Prompt</option>
          <option value="pr">PR</option>
        </select>
        <input
          type="search"
          placeholder="Filter by artifact..."
          value={artifactFilter}
          onChange={(e) => setArtifactFilter(e.target.value)}
          style={{ ...inputStyle, flex: "0 0 180px" }}
          aria-label="Filter by artifact"
        />
      </div>

      {/* Content */}
      {loading && <p style={{ color: "#555" }}>Loading...</p>}

      {!loading && error && (
        <div style={bannerError}>
          <strong>Error:</strong> {error}{" "}
          <button
            onClick={() => fetchChangeSets(searchQuery, statusFilter, entryPointFilter, artifactFilter)}
            style={{ marginLeft: "0.75rem", ...btnSecondaryStyle }}
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && changeSets.length === 0 && (
        <p style={{ color: "#555", textAlign: "center", marginTop: "3rem" }}>
          No change sets found. Try adjusting the filter or{" "}
          <Link to="/change-sets/new">create a new one</Link>.
        </p>
      )}

      {!loading && !error && changeSets.length > 0 && (
        <table style={tableStyle}>
          <thead>
            <tr>
              <th style={thStyle}>Title</th>
              <th style={thStyle}>Status</th>
              <th style={thStyle}>Entry Point</th>
              <th style={thStyle}>Requested By</th>
              <th style={thStyle}>Created At</th>
            </tr>
          </thead>
          <tbody>
            {changeSets.map((cs) => (
              <tr
                key={cs.id}
                style={trStyle}
                onMouseEnter={(e) => (e.currentTarget.style.background = "#f5f8ff")}
                onMouseLeave={(e) => (e.currentTarget.style.background = "")}
              >
                <td style={tdStyle}>
                  <Link to={`/change-sets/${cs.id}`} style={{ color: "#0078d4", textDecoration: "none", fontWeight: 600 }}>
                    {cs.title}
                  </Link>
                </td>
                <td style={tdStyle}>
                  <StatusBadge status={cs.status as ChangeSetStatus} />
                </td>
                <td style={tdStyle}>{cs.entry_point}</td>
                <td style={tdStyle}>{cs.requested_by ?? <span style={{ color: "#999" }}>--</span>}</td>
                <td style={tdStyle}>{cs.created_at.slice(0, 10)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

const inputStyle: React.CSSProperties = {
  padding: "0.45rem 0.75rem",
  fontSize: "0.9rem",
  border: "1px solid #ccc",
  borderRadius: 4,
  boxSizing: "border-box",
};

const btnBase: React.CSSProperties = {
  padding: "0.45rem 1rem",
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

const tableStyle: React.CSSProperties = {
  width: "100%",
  borderCollapse: "collapse",
  fontSize: "0.9rem",
};

const thStyle: React.CSSProperties = {
  textAlign: "left",
  padding: "0.6rem 0.75rem",
  borderBottom: "2px solid #ddd",
  fontWeight: 700,
  color: "#333",
  whiteSpace: "nowrap",
};

const tdStyle: React.CSSProperties = {
  padding: "0.6rem 0.75rem",
  borderBottom: "1px solid #eee",
  verticalAlign: "middle",
};

const trStyle: React.CSSProperties = {
  transition: "background 0.1s",
};

const bannerError: React.CSSProperties = {
  padding: "0.85rem 1rem",
  borderRadius: 4,
  fontSize: "0.9rem",
  background: "#fde7e9",
  color: "#6e0e0e",
  border: "1px solid #e8a0a5",
  display: "flex",
  alignItems: "center",
  flexWrap: "wrap",
  gap: "0.25rem",
};
