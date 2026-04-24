import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { applyChangeSet, getChangeSet, getInterestedParties, getTerraformPlan, patchAffectedArtifacts, promoteChangeSet, runTerraformApply, runTerraformDrift, runTerraformImport, updateChangeSetStatus } from "../api/changeSets";
import ApplyLogDrawer from "../components/ApplyLogDrawer";
import StatusBadge from "../components/StatusBadge";
import type { ChangeSet, ChangeSetStatus, TerraformApplyResult, TerraformDriftResult, TerraformImportResult, TerraformPlanResult } from "../types";

export default function ChangeSetDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [changeSet, setChangeSet] = useState<ChangeSet | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [approving, setApproving] = useState(false);
  const [applying, setApplying] = useState(false);
  const [promoting, setPromoting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [planResult, setPlanResult] = useState<TerraformPlanResult | null>(null);
  const [planLoading, setPlanLoading] = useState(false);
  const [planError, setPlanError] = useState<string | null>(null);
  const [tfApplyResult, setTfApplyResult] = useState<TerraformApplyResult | null>(null);
  const [tfApplyLoading, setTfApplyLoading] = useState(false);
  const [tfApplyError, setTfApplyError] = useState<string | null>(null);
  const [driftResult, setDriftResult] = useState<TerraformDriftResult | null>(null);
  const [driftLoading, setDriftLoading] = useState(false);
  const [driftError, setDriftError] = useState<string | null>(null);
  const [importResult, setImportResult] = useState<TerraformImportResult | null>(null);
  const [importLoading, setImportLoading] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [artifactInput, setArtifactInput] = useState("");
  const [artifactsUpdating, setArtifactsUpdating] = useState(false);
  const [artifactsError, setArtifactsError] = useState<string | null>(null);
  const [interestedParties, setInterestedParties] = useState<string[] | null>(null);
  const [logDrawerOpen, setLogDrawerOpen] = useState(false);

  function fetchDetail() {
    if (!id) return;
    setLoading(true);
    setError(null);
    setActionError(null);
    setPlanResult(null);
    setPlanError(null);
    getChangeSet(id)
      .then((data) => {
        setChangeSet(data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to load change set.";
        setError(msg);
        setLoading(false);
      });
  }

  function handleApprove() {
    if (!id) return;
    setApproving(true);
    setActionError(null);
    updateChangeSetStatus(id, "approved")
      .then((updated) => {
        setChangeSet(updated);
        setApproving(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to approve change set.";
        setActionError(msg);
        setApproving(false);
      });
  }

  function handleApply() {
    if (!id) return;
    setApplying(true);
    setActionError(null);
    applyChangeSet(id)
      .then((updated) => {
        setChangeSet(updated);
        setApplying(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to apply change set.";
        setActionError(msg);
        setApplying(false);
      });
  }

  function handlePromote() {
    if (!id) return;
    setPromoting(true);
    setActionError(null);
    promoteChangeSet(id)
      .then((updated) => {
        setChangeSet(updated);
        setPromoting(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to promote change set.";
        setActionError(msg);
        setPromoting(false);
      });
  }

  function handlePreviewPlan() {
    if (!id) return;
    setPlanLoading(true);
    setPlanError(null);
    setPlanResult(null);
    getTerraformPlan(id)
      .then((result) => {
        setPlanResult(result);
        setPlanLoading(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to run terraform plan.";
        setPlanError(msg);
        setPlanLoading(false);
      });
  }

  function handleTerraformApply() {
    if (!id) return;
    setTfApplyLoading(true);
    setTfApplyError(null);
    setTfApplyResult(null);
    runTerraformApply(id)
      .then((result) => {
        setTfApplyResult(result);
        setTfApplyLoading(false);
        // Re-fetch the change set so status badge and available actions update
        getChangeSet(id)
          .then(setChangeSet)
          .catch(() => undefined);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to run terraform apply.";
        setTfApplyError(msg);
        setTfApplyLoading(false);
      });
  }

  function handleDriftCheck() {
    if (!id) return;
    setDriftLoading(true);
    setDriftError(null);
    setDriftResult(null);
    runTerraformDrift(id)
      .then((result) => {
        setDriftResult(result);
        setDriftLoading(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Drift check failed.";
        setDriftError(msg);
        setDriftLoading(false);
      });
  }

  function handleTerraformImport() {
    if (!id) return;
    setImportLoading(true);
    setImportError(null);
    setImportResult(null);
    runTerraformImport(id)
      .then((result) => {
        setImportResult(result);
        setImportLoading(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Import failed.";
        setImportError(msg);
        setImportLoading(false);
      });
  }

  function handleAddArtifact() {
    if (!id || !changeSet) return;
    const trimmed = artifactInput.trim();
    if (!trimmed) return;
    const current = changeSet.affected_artifacts ?? [];
    if (current.includes(trimmed)) {
      setArtifactInput("");
      return;
    }
    const updated = [...current, trimmed];
    setArtifactsUpdating(true);
    setArtifactsError(null);
    patchAffectedArtifacts(id, updated)
      .then((cs) => {
        setChangeSet(cs);
        setArtifactInput("");
        setArtifactsUpdating(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to update artifacts.";
        setArtifactsError(msg);
        setArtifactsUpdating(false);
      });
  }

  function handleRemoveArtifact(artifact: string) {
    if (!id || !changeSet) return;
    const updated = (changeSet.affected_artifacts ?? []).filter((a) => a !== artifact);
    setArtifactsUpdating(true);
    setArtifactsError(null);
    patchAffectedArtifacts(id, updated)
      .then((cs) => {
        setChangeSet(cs);
        setArtifactsUpdating(false);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : "Failed to update artifacts.";
        setArtifactsError(msg);
        setArtifactsUpdating(false);
      });
  }

  useEffect(() => {
    fetchDetail();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const SHOW_INTERESTED_STATUSES = ["proposed", "approved", "applied", "promoted"];
  useEffect(() => {
    if (!id || !changeSet || !SHOW_INTERESTED_STATUSES.includes(changeSet.status)) return;
    getInterestedParties(id)
      .then((data) => setInterestedParties(data.subscribers))
      .catch(() => setInterestedParties([]));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, changeSet?.status]);

  return (
    <div style={{ maxWidth: 720 }}>
      <div style={{ marginBottom: "1rem" }}>
        <Link to="/change-sets" style={{ color: "#0078d4", fontSize: "0.9rem" }}>
          &larr; Back to Catalog
        </Link>
      </div>

      {loading && <p style={{ color: "#555" }}>Loading...</p>}

      {!loading && error && (
        <div style={bannerError}>
          <strong>Error:</strong> {error}{" "}
          <button onClick={fetchDetail} style={{ marginLeft: "0.75rem", ...btnSecondaryStyle }}>
            Retry
          </button>
        </div>
      )}

      {!loading && !error && changeSet && (
        <>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.5rem" }}>
            <h2 style={{ margin: 0 }}>{changeSet.title}</h2>
            <StatusBadge status={changeSet.status as ChangeSetStatus} />
          </div>

          {/* Metadata grid */}
          <dl style={dlStyle}>
            <div style={dlRowStyle}>
              <dt style={dtStyle}>ID</dt>
              <dd style={ddStyle}>{changeSet.id}</dd>
            </div>
            <div style={dlRowStyle}>
              <dt style={dtStyle}>Entry Point</dt>
              <dd style={ddStyle}>{changeSet.entry_point}</dd>
            </div>
            <div style={dlRowStyle}>
              <dt style={dtStyle}>Requested By</dt>
              <dd style={ddStyle}>{changeSet.requested_by ?? <span style={{ color: "#999" }}>--</span>}</dd>
            </div>
            <div style={dlRowStyle}>
              <dt style={dtStyle}>Created At</dt>
              <dd style={ddStyle}>{changeSet.created_at.slice(0, 10)}</dd>
            </div>
            <div style={dlRowStyle}>
              <dt style={dtStyle}>Updated At</dt>
              <dd style={ddStyle}>{changeSet.updated_at.slice(0, 10)}</dd>
            </div>
            {changeSet.promoted_at && (
              <div style={dlRowStyle}>
                <dt style={dtStyle}>Promoted At</dt>
                <dd style={ddStyle}>{changeSet.promoted_at.slice(0, 10)}</dd>
              </div>
            )}
          </dl>

          {/* Action bar */}
          <div style={{ display: "flex", gap: "0.75rem", marginTop: "1.25rem", alignItems: "center", flexWrap: "wrap" }}>
            {changeSet.status === "proposed" && (
              <button
                onClick={handleApprove}
                disabled={approving || applying}
                style={{ ...btnBase, background: "#0078d4", color: "#fff", opacity: approving || applying ? 0.7 : 1 }}
              >
                {approving ? "Approving..." : "Approve"}
              </button>
            )}
            {changeSet.status === "approved" && (
              <>
                <button
                  onClick={handlePreviewPlan}
                  disabled={applying || planLoading || tfApplyLoading}
                  style={{ ...btnBase, background: "#5c2d91", color: "#fff", opacity: applying || planLoading || tfApplyLoading ? 0.7 : 1 }}
                >
                  {planLoading ? "Loading Plan..." : "Preview IaC Plan"}
                </button>
                <button
                  onClick={handleTerraformApply}
                  disabled={applying || tfApplyLoading || planLoading}
                  style={{ ...btnBase, background: "#004578", color: "#fff", opacity: applying || tfApplyLoading || planLoading ? 0.7 : 1 }}
                >
                  {tfApplyLoading ? "Applying IaC..." : "Terraform Apply"}
                </button>
                <button
                  onClick={handleDriftCheck}
                  disabled={driftLoading}
                  style={{ ...btnBase, background: "#6b3a00", color: "#fff", opacity: driftLoading ? 0.7 : 1 }}
                >
                  {driftLoading ? "Checking..." : "Check Drift"}
                </button>
                <button
                  onClick={handleTerraformImport}
                  disabled={importLoading}
                  style={{ ...btnBase, background: "#004b50", color: "#fff", opacity: importLoading ? 0.7 : 1 }}
                >
                  {importLoading ? "Importing..." : "Run Import"}
                </button>
                <button
                  onClick={handleApply}
                  disabled={approving || applying}
                  style={{ ...btnBase, background: "#107c10", color: "#fff", opacity: approving || applying ? 0.7 : 1 }}
                >
                  {applying ? "Applying..." : "Apply"}
                </button>
              </>
            )}
            {changeSet.status === "applied" && (
              <>
                <button
                  onClick={handleDriftCheck}
                  disabled={driftLoading}
                  style={{ ...btnBase, background: "#6b3a00", color: "#fff", opacity: driftLoading ? 0.7 : 1 }}
                >
                  {driftLoading ? "Checking..." : "Check Drift"}
                </button>
                <button
                  onClick={handleTerraformImport}
                  disabled={importLoading}
                  style={{ ...btnBase, background: "#004b50", color: "#fff", opacity: importLoading ? 0.7 : 1 }}
                >
                  {importLoading ? "Importing..." : "Run Import"}
                </button>
                <button
                  onClick={handlePromote}
                  disabled={promoting}
                  style={{ ...btnBase, background: "#c83200", color: "#fff", opacity: promoting ? 0.7 : 1 }}
                >
                  {promoting ? "Promoting..." : "Promote to Production"}
                </button>
              </>
            )}
            {changeSet.status !== "proposed" && changeSet.status !== "approved" && changeSet.status !== "applied" && (
              <p style={{ margin: 0, color: "#555", fontSize: "0.9rem" }}>
                No actions available for status: <strong>{changeSet.status}</strong>
              </p>
            )}
            {changeSet.apply_status !== "idle" && (
              <button
                onClick={() => setLogDrawerOpen(true)}
                style={{ ...btnBase, background: "#333", color: "#d4d4d4", border: "1px solid #555" }}
              >
                View Apply Log
              </button>
            )}
          </div>

          {actionError && (
            <div style={{ ...bannerError, marginTop: "0.75rem" }}>
              <strong>Error:</strong> {actionError}{" "}
              <button
                onClick={
                  changeSet.status === "proposed"
                    ? handleApprove
                    : changeSet.status === "applied"
                    ? handlePromote
                    : handleApply
                }
                style={{ marginLeft: "0.75rem", ...btnSecondaryStyle }}
              >
                Retry
              </button>
            </div>
          )}

          {/* Description */}
          <section style={{ marginTop: "1.5rem" }}>
            <h3 style={sectionHeadingStyle}>Description</h3>
            {changeSet.description ? (
              <p style={{ margin: 0, lineHeight: 1.6 }}>{changeSet.description}</p>
            ) : (
              <p style={{ margin: 0, color: "#999", fontStyle: "italic" }}>(none)</p>
            )}
          </section>

          {/* Change Payload */}
          <section style={{ marginTop: "1.5rem" }}>
            <h3 style={sectionHeadingStyle}>Change Payload</h3>
            <pre style={payloadStyle}>
              {changeSet.change_payload != null
                ? JSON.stringify(changeSet.change_payload, null, 2)
                : "(none)"}
            </pre>
          </section>

          {/* IaC Plan Preview */}
          {(planLoading || planResult || planError) && (
            <section style={{ marginTop: "1.5rem" }}>
              <h3 style={sectionHeadingStyle}>IaC Plan Preview</h3>
              {planLoading && <p style={{ color: "#555", margin: 0 }}>Running terraform plan...</p>}
              {planError && (
                <div style={bannerError}>
                  <strong>Plan error:</strong> {planError}
                </div>
              )}
              {planResult && (
                <details open style={{ margin: 0 }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "0.9rem", padding: "0.4rem 0", userSelect: "none" }}>
                    {planResult.has_changes
                      ? "Changes detected -- expand to review"
                      : "No infrastructure changes"}
                    {" "}
                    <span style={{ fontWeight: 400, color: "#555" }}>
                      (exit code {planResult.exit_code})
                    </span>
                  </summary>
                  <pre style={planOutputStyle}>{planResult.plan_output || "(no output)"}</pre>
                </details>
              )}
            </section>
          )}

          {/* IaC Apply Output */}
          {(tfApplyLoading || tfApplyResult || tfApplyError) && (
            <section style={{ marginTop: "1.5rem" }}>
              <h3 style={sectionHeadingStyle}>Terraform Apply</h3>
              {tfApplyLoading && <p style={{ color: "#555", margin: 0 }}>Running terraform apply...</p>}
              {tfApplyError && (
                <div style={bannerError}>
                  <strong>Apply error:</strong> {tfApplyError}
                </div>
              )}
              {tfApplyResult && (
                <>
                  <div style={{ marginBottom: "0.5rem" }}>
                    <span
                      style={{
                        display: "inline-block",
                        padding: "0.2rem 0.65rem",
                        borderRadius: 12,
                        fontSize: "0.82rem",
                        fontWeight: 700,
                        background: tfApplyResult.success ? "#dff6dd" : "#fde7e9",
                        color: tfApplyResult.success ? "#1e5b1e" : "#6e0e0e",
                        border: `1px solid ${tfApplyResult.success ? "#a8d5a2" : "#e8a0a5"}`,
                      }}
                    >
                      {tfApplyResult.success ? "Success" : "Failed"}
                    </span>
                  </div>
                  {tfApplyResult.error && (
                    <div style={{ ...bannerError, marginBottom: "0.5rem" }}>
                      <strong>Error:</strong> {tfApplyResult.error}
                    </div>
                  )}
                  <pre style={planOutputStyle}>{tfApplyResult.apply_output || "(no output)"}</pre>
                </>
              )}
            </section>
          )}

          {/* Drift Detection */}
          {(driftLoading || driftResult || driftError) && (
            <section style={{ marginTop: "1.5rem" }}>
              <h3 style={sectionHeadingStyle}>Drift Detection</h3>
              {driftLoading && <p style={{ color: "#555", margin: 0 }}>Running drift check...</p>}
              {driftError && (
                <div style={bannerError}>
                  <strong>Drift check error:</strong> {driftError}
                </div>
              )}
              {driftResult && !driftResult.success && driftResult.error && (
                <div style={bannerError}>
                  <strong>Error:</strong> {driftResult.error}
                </div>
              )}
              {driftResult && driftResult.success && !driftResult.has_drift && (
                <p style={{ margin: 0, color: "#107c10", fontWeight: 600, fontSize: "0.9rem" }}>
                  No drift detected -- deployed state matches IaC configuration.
                </p>
              )}
              {driftResult && driftResult.success && driftResult.has_drift && (
                <>
                  <p style={{ margin: "0 0 0.5rem", color: "#6b3a00", fontWeight: 600, fontSize: "0.9rem" }}>
                    Drift detected -- {driftResult.resources.length} resource(s) differ from IaC state.
                  </p>
                  <table style={driftTableStyle}>
                    <thead>
                      <tr>
                        <th style={driftThStyle}>Resource Address</th>
                        <th style={{ ...driftThStyle, width: 100 }}>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {driftResult.resources.map((r) => (
                        <tr key={r.address}>
                          <td style={{ ...driftTdStyle, fontFamily: "monospace", fontSize: "0.82rem" }}>{r.address}</td>
                          <td style={{ ...driftTdStyle, ...driftActionStyle(r.action) }}>{r.action}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </section>
          )}

          {/* Terraform Import */}
          {(importLoading || importResult || importError) && (
            <section style={{ marginTop: "1.5rem" }}>
              <h3 style={sectionHeadingStyle}>Terraform Import</h3>
              {importLoading && <p style={{ color: "#555", margin: 0 }}>Running terraform import...</p>}
              {importError && (
                <div style={bannerError}>
                  <strong>Import error:</strong> {importError}
                </div>
              )}
              {importResult && (
                <>
                  <div style={{ marginBottom: "0.5rem" }}>
                    <span
                      style={{
                        display: "inline-block",
                        padding: "0.2rem 0.65rem",
                        borderRadius: 12,
                        fontSize: "0.82rem",
                        fontWeight: 700,
                        background: importResult.success ? "#dff6dd" : "#fde7e9",
                        color: importResult.success ? "#1e5b1e" : "#6e0e0e",
                        border: `1px solid ${importResult.success ? "#a8d5a2" : "#e8a0a5"}`,
                      }}
                    >
                      {importResult.success ? "Success" : "Failed"}
                    </span>
                  </div>
                  {importResult.error && (
                    <div style={{ ...bannerError, marginBottom: "0.5rem" }}>
                      <strong>Error:</strong> {importResult.error}
                    </div>
                  )}
                  <pre style={planOutputStyle}>{importResult.import_output || "(no output)"}</pre>
                </>
              )}
            </section>
          )}

          {/* Affected Artifacts */}
          <section style={{ marginTop: "1.5rem" }}>
            <h3 style={sectionHeadingStyle}>Affected Artifacts</h3>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginBottom: "0.6rem" }}>
              {(changeSet.affected_artifacts ?? []).length === 0 && (
                <span style={{ color: "#999", fontStyle: "italic", fontSize: "0.9rem" }}>(none)</span>
              )}
              {(changeSet.affected_artifacts ?? []).map((artifact) => (
                <span key={artifact} style={artifactTagStyle}>
                  {artifact}
                  <button
                    onClick={() => handleRemoveArtifact(artifact)}
                    disabled={artifactsUpdating}
                    aria-label={`Remove ${artifact}`}
                    style={artifactRemoveBtnStyle}
                  >
                    &times;
                  </button>
                </span>
              ))}
            </div>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input
                type="text"
                value={artifactInput}
                onChange={(e) => setArtifactInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") handleAddArtifact(); }}
                placeholder="e.g. Custom.StoryPoints"
                disabled={artifactsUpdating}
                style={artifactInputStyle}
              />
              <button
                onClick={handleAddArtifact}
                disabled={artifactsUpdating || !artifactInput.trim()}
                style={{ ...btnBase, background: "#0078d4", color: "#fff", opacity: artifactsUpdating || !artifactInput.trim() ? 0.6 : 1 }}
              >
                {artifactsUpdating ? "Saving..." : "Add"}
              </button>
            </div>
            {artifactsError && (
              <div style={{ ...bannerError, marginTop: "0.5rem" }}>
                <strong>Error:</strong> {artifactsError}
              </div>
            )}
          </section>

          {/* IaC PR Link */}
          {changeSet.iac_pr_url && (
            <section style={{ marginTop: "1.25rem" }}>
              <h3 style={sectionHeadingStyle}>IaC Pull Request</h3>
              <a
                href={changeSet.iac_pr_url}
                target="_blank"
                rel="noreferrer"
                style={{ color: "#0078d4", wordBreak: "break-all" }}
              >
                {changeSet.iac_pr_url}
              </a>
            </section>
          )}

          {/* Interested Parties */}
          {SHOW_INTERESTED_STATUSES.includes(changeSet.status) && (
            <section style={{ marginTop: "1.5rem" }}>
              <h3 style={sectionHeadingStyle}>Interested Parties</h3>
              {interestedParties === null && (
                <p style={{ margin: 0, color: "#999", fontSize: "0.9rem" }}>Loading...</p>
              )}
              {interestedParties !== null && interestedParties.length === 0 && (
                <p style={{ margin: 0, color: "#999", fontStyle: "italic", fontSize: "0.9rem" }}>
                  No subscribers matched the affected artifacts.
                </p>
              )}
              {interestedParties !== null && interestedParties.length > 0 && (
                <ul style={{ margin: 0, paddingLeft: "1.25rem", fontSize: "0.9rem" }}>
                  {interestedParties.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              )}
            </section>
          )}

          <ApplyLogDrawer
            changeSetId={changeSet.id}
            applyStatus={changeSet.apply_status}
            open={logDrawerOpen}
            onClose={() => setLogDrawerOpen(false)}
          />
        </>
      )}
    </div>
  );
}

const btnBase: React.CSSProperties = {
  padding: "0.45rem 1rem",
  fontSize: "0.9rem",
  borderRadius: 4,
  border: "none",
  cursor: "pointer",
  fontWeight: 600,
};

const btnSecondaryStyle: React.CSSProperties = {
  ...btnBase,
  background: "#e1ecf4",
  color: "#0057a8",
  border: "1px solid #0078d4",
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

const dlStyle: React.CSSProperties = {
  margin: "1.25rem 0 0",
  padding: 0,
  border: "1px solid #e0e0e0",
  borderRadius: 4,
  overflow: "hidden",
};

const dlRowStyle: React.CSSProperties = {
  display: "flex",
  borderBottom: "1px solid #e0e0e0",
};

const dtStyle: React.CSSProperties = {
  flex: "0 0 140px",
  padding: "0.55rem 0.75rem",
  fontWeight: 600,
  fontSize: "0.88rem",
  color: "#555",
  background: "#f7f7f7",
  borderRight: "1px solid #e0e0e0",
};

const ddStyle: React.CSSProperties = {
  flex: 1,
  padding: "0.55rem 0.75rem",
  margin: 0,
  fontSize: "0.9rem",
  wordBreak: "break-all",
};

const sectionHeadingStyle: React.CSSProperties = {
  fontSize: "0.95rem",
  fontWeight: 700,
  marginBottom: "0.5rem",
  color: "#333",
};

const payloadStyle: React.CSSProperties = {
  background: "#f5f5f5",
  border: "1px solid #ddd",
  borderRadius: 4,
  padding: "0.75rem 1rem",
  fontSize: "0.85rem",
  overflowX: "auto",
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
  maxHeight: 400,
  overflowY: "auto",
  margin: 0,
};

const planOutputStyle: React.CSSProperties = {
  background: "#1e1e1e",
  color: "#d4d4d4",
  border: "1px solid #444",
  borderRadius: 4,
  padding: "0.75rem 1rem",
  fontSize: "0.82rem",
  overflowX: "auto",
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
  maxHeight: 400,
  overflowY: "auto",
  margin: "0.5rem 0 0",
};

const artifactTagStyle: React.CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: "0.3rem",
  background: "#e8f0fe",
  color: "#1a3c78",
  border: "1px solid #b3c8f5",
  borderRadius: 12,
  padding: "0.2rem 0.6rem",
  fontSize: "0.82rem",
  fontFamily: "monospace",
};

const artifactRemoveBtnStyle: React.CSSProperties = {
  background: "none",
  border: "none",
  cursor: "pointer",
  color: "#555",
  padding: 0,
  fontSize: "1rem",
  lineHeight: 1,
  fontWeight: 700,
};

const artifactInputStyle: React.CSSProperties = {
  flex: 1,
  maxWidth: 320,
  padding: "0.4rem 0.6rem",
  fontSize: "0.88rem",
  border: "1px solid #ccc",
  borderRadius: 4,
  fontFamily: "monospace",
};

const driftTableStyle: React.CSSProperties = {
  width: "100%",
  borderCollapse: "collapse",
  fontSize: "0.88rem",
  marginTop: "0.25rem",
};

const driftThStyle: React.CSSProperties = {
  textAlign: "left",
  padding: "0.4rem 0.6rem",
  background: "#f5f5f5",
  border: "1px solid #ddd",
  fontWeight: 600,
  fontSize: "0.82rem",
  color: "#444",
};

const driftTdStyle: React.CSSProperties = {
  padding: "0.4rem 0.6rem",
  border: "1px solid #ddd",
  verticalAlign: "middle",
};

function driftActionStyle(action: string): React.CSSProperties {
  if (action === "delete") return { color: "#a4000a", fontWeight: 700 };
  if (action === "create") return { color: "#107c10", fontWeight: 700 };
  return { color: "#6b3a00", fontWeight: 600 };
}
