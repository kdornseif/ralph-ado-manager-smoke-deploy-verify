import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { createChangeSet, generateProposal, generateProposalFromPr, updateChangeSetStatus } from "../api/changeSets";
import type { ChangeSetCreate } from "../types";

type InputMode = "prompt" | "from-pr";

type PageState =
  | { kind: "prompt" }
  | { kind: "generating" }
  | { kind: "draft"; draft: ChangeSetCreate }
  | { kind: "saving"; draft: ChangeSetCreate }
  | { kind: "error"; message: string; from: "generate" | "save"; draft?: ChangeSetCreate };

const LS_ORG_URL = "ado_org_url";

export default function NewChangeSetPage() {
  const navigate = useNavigate();
  const [inputMode, setInputMode] = useState<InputMode>("prompt");
  const [prompt, setPrompt] = useState("");
  const [prUrl, setPrUrl] = useState("");
  const [state, setState] = useState<PageState>({ kind: "prompt" });

  // Editable draft fields
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [requestedBy, setRequestedBy] = useState(
    () => localStorage.getItem(LS_ORG_URL) ?? "",
  );
  const [changePayload, setChangePayload] = useState<Record<string, unknown> | null>(null);

  function loadDraft(draft: ChangeSetCreate) {
    setTitle(draft.title);
    setDescription(draft.description ?? "");
    setRequestedBy(draft.requested_by ?? localStorage.getItem(LS_ORG_URL) ?? "");
    setChangePayload(draft.change_payload ?? null);
    setState({ kind: "draft", draft });
  }

  async function handleGenerate() {
    if (!prompt.trim()) return;
    setState({ kind: "generating" });
    try {
      const draft = await generateProposal(prompt.trim());
      loadDraft(draft);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Unknown error occurred.";
      setState({ kind: "error", message, from: "generate" });
    }
  }

  async function handleGenerateFromPr() {
    if (!prUrl.trim()) return;
    setState({ kind: "generating" });
    try {
      const draft = await generateProposalFromPr(prUrl.trim());
      loadDraft(draft);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Unknown error occurred.";
      setState({ kind: "error", message, from: "generate" });
    }
  }

  async function handleSave() {
    const body: ChangeSetCreate = {
      title: title.trim(),
      description: description.trim() || undefined,
      entry_point: inputMode === "from-pr" ? "pr" : "prompt",
      requested_by: requestedBy.trim() || undefined,
      change_payload: changePayload ?? undefined,
    };
    setState({ kind: "saving", draft: body });
    try {
      const saved = await createChangeSet(body);
      await updateChangeSetStatus(saved.id, "proposed");
      navigate(`/change-sets/${saved.id}`);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Unknown error occurred.";
      setState({ kind: "error", message, from: "save", draft: body });
    }
  }

  function handleStartOver() {
    setPrompt("");
    setPrUrl("");
    setTitle("");
    setDescription("");
    setRequestedBy(localStorage.getItem(LS_ORG_URL) ?? "");
    setChangePayload(null);
    setState({ kind: "prompt" });
  }

  function handleSwitchMode(mode: InputMode) {
    if (mode === inputMode) return;
    setInputMode(mode);
    handleStartOver();
  }

  const isGenerating = state.kind === "generating";
  const isSaving = state.kind === "saving";
  const showDraft =
    state.kind === "draft" ||
    state.kind === "saving" ||
    (state.kind === "error" && state.from === "save");

  return (
    <div style={{ maxWidth: 680 }}>
      <h2>New Change Set</h2>

      {/* Tab switcher */}
      <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1.5rem" }}>
        <button
          onClick={() => handleSwitchMode("prompt")}
          style={inputMode === "prompt" ? btnPrimaryStyle : btnSecondaryStyle}
        >
          From Prompt
        </button>
        <button
          onClick={() => handleSwitchMode("from-pr")}
          style={inputMode === "from-pr" ? btnPrimaryStyle : btnSecondaryStyle}
        >
          From PR
        </button>
      </div>

      <p style={{ color: "#555", marginBottom: "1.5rem" }}>
        {inputMode === "prompt"
          ? "Describe the ADO configuration change you want to make. The AI will generate a draft Config Change Set for your review before saving."
          : "Paste an Azure DevOps pull request URL and the AI will generate a Config Change Set draft from the PR description and diff."}
      </p>

      {/* Prompt section -- visible in prompt mode until draft is shown */}
      {!showDraft && inputMode === "prompt" && (
        <>
          <div style={{ marginBottom: "1rem" }}>
            <label htmlFor="prompt" style={labelStyle}>
              What change do you need?
            </label>
            <textarea
              id="prompt"
              rows={4}
              placeholder={
                'e.g. "Add a custom text field called Customer Segment to the Bug work item type in the Contoso project."'
              }
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              disabled={isGenerating}
              style={{ ...inputStyle, resize: "vertical" }}
            />
          </div>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            <button
              onClick={handleGenerate}
              disabled={isGenerating || !prompt.trim()}
              style={isGenerating || !prompt.trim() ? btnDisabledStyle : btnPrimaryStyle}
            >
              {isGenerating ? "Generating..." : "Generate Proposal"}
            </button>
            {isGenerating && (
              <span style={{ color: "#555", fontSize: "0.9rem" }}>
                Calling AI -- this may take a few seconds...
              </span>
            )}
          </div>

          {state.kind === "error" && state.from === "generate" && (
            <div style={bannerError}>
              <strong>Generation failed:</strong> {state.message}
            </div>
          )}
        </>
      )}

      {/* From PR section -- visible in from-pr mode until draft is shown */}
      {!showDraft && inputMode === "from-pr" && (
        <>
          <div style={{ marginBottom: "1rem" }}>
            <label htmlFor="pr-url" style={labelStyle}>
              Pull Request URL
            </label>
            <input
              id="pr-url"
              type="text"
              placeholder="https://dev.azure.com/my-org/my-project/_git/my-repo/pullrequests/42"
              value={prUrl}
              onChange={(e) => setPrUrl(e.target.value)}
              disabled={isGenerating}
              style={inputStyle}
            />
          </div>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            <button
              onClick={handleGenerateFromPr}
              disabled={isGenerating || !prUrl.trim()}
              style={isGenerating || !prUrl.trim() ? btnDisabledStyle : btnPrimaryStyle}
            >
              {isGenerating ? "Generating..." : "Generate from PR"}
            </button>
            {isGenerating && (
              <span style={{ color: "#555", fontSize: "0.9rem" }}>
                Calling AI -- this may take a few seconds...
              </span>
            )}
          </div>

          {state.kind === "error" && state.from === "generate" && (
            <div style={bannerError}>
              <strong>Generation failed:</strong> {state.message}
            </div>
          )}
        </>
      )}

      {/* Draft review section */}
      {showDraft && (
        <>
          <div style={draftBanner}>
            AI draft generated. Review and edit before saving.
          </div>

          <div style={{ marginBottom: "1rem" }}>
            <label htmlFor="title" style={labelStyle}>
              Title
            </label>
            <input
              id="title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              disabled={isSaving}
              style={inputStyle}
            />
          </div>

          <div style={{ marginBottom: "1rem" }}>
            <label htmlFor="description" style={labelStyle}>
              Description
            </label>
            <textarea
              id="description"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={isSaving}
              style={{ ...inputStyle, resize: "vertical" }}
            />
          </div>

          <div style={{ marginBottom: "1rem" }}>
            <label htmlFor="requested-by" style={labelStyle}>
              Requested By
            </label>
            <input
              id="requested-by"
              type="text"
              value={requestedBy}
              onChange={(e) => setRequestedBy(e.target.value)}
              disabled={isSaving}
              style={inputStyle}
            />
          </div>

          <div style={{ marginBottom: "1.5rem" }}>
            <label style={labelStyle}>Change Payload (read-only)</label>
            <pre style={payloadStyle}>
              {changePayload != null
                ? JSON.stringify(changePayload, null, 2)
                : "(none)"}
            </pre>
          </div>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
            <button
              onClick={handleSave}
              disabled={isSaving || !title.trim()}
              style={isSaving || !title.trim() ? btnDisabledStyle : btnPrimaryStyle}
            >
              {isSaving ? "Saving..." : "Save as Proposed"}
            </button>
            <button
              onClick={handleStartOver}
              disabled={isSaving}
              style={isSaving ? btnDisabledStyle : btnSecondaryStyle}
            >
              Start Over
            </button>
          </div>

          {state.kind === "error" && state.from === "save" && (
            <div style={bannerError}>
              <strong>Save failed:</strong> {state.message}
            </div>
          )}
        </>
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

const payloadStyle: React.CSSProperties = {
  background: "#f5f5f5",
  border: "1px solid #ddd",
  borderRadius: 4,
  padding: "0.75rem 1rem",
  fontSize: "0.85rem",
  overflowX: "auto",
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
  maxHeight: 300,
  overflowY: "auto",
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

const bannerError: React.CSSProperties = {
  marginTop: "1.25rem",
  padding: "0.85rem 1rem",
  borderRadius: 4,
  fontSize: "0.9rem",
  background: "#fde7e9",
  color: "#6e0e0e",
  border: "1px solid #e8a0a5",
};

const draftBanner: React.CSSProperties = {
  marginBottom: "1.25rem",
  padding: "0.65rem 1rem",
  borderRadius: 4,
  fontSize: "0.9rem",
  background: "#fff4ce",
  color: "#5c4000",
  border: "1px solid #f0c040",
};
