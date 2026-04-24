# ADO Manager

ADO Manager is a governed, AI-assisted change pipeline for Azure DevOps (ADO) configuration.
It lets engineers propose configuration changes (work item types, custom fields, etc.) through
natural-language prompts or pull requests, review and approve them via a web UI, apply them to
a sandbox or production ADO organization, and build a reusable catalog of every change made --
so that past work informs future work for both humans and AI.

---

## Architecture Overview

```
Browser (React/Vite :5173)
        |
        | HTTP/JSON
        v
FastAPI backend (:8000)
  |            |            |
  v            v            v
SQLite       ADO REST     LLM API
(change      API          (OpenAI-
 catalog)    (PAT auth)    compatible)
        |
        v
  infra/ (Terraform)
  azuredevops provider
  (IaC for WITs + fields)
```

| Component | Location | Role |
|---|---|---|
| Frontend | `frontend/` | React + TypeScript (Vite). UI for prompts, catalog, settings. |
| Backend | `backend/` | Python FastAPI. REST API for change-set CRUD, AI proposals, sandbox apply. |
| Database | `ralph_ado.db` | SQLite via SQLAlchemy. Stores all Config Change Sets. |
| ADO Client | `backend/src/ralph_ado/ado_client.py` | Authenticates to ADO via PAT; reads org structure and applies changes. |
| AI Engine | `backend/src/ralph_ado/ai_engine.py` | Calls an LLM to draft change sets; injects catalog history as context. |
| Terraform | `infra/` | IaC skeleton for work item types and custom fields via `microsoft/azuredevops` provider. |
| Dev script | `dev.sh` | Starts backend and frontend concurrently; auto-creates virtualenv and installs deps on first run. |

---

## Prerequisites

| Tool | Version |
|---|---|
| Python | 3.11+ |
| Node.js | 18+ |
| Terraform | 1.5+ (optional -- only needed to run `infra/`) |

---

## Local Development Setup

### 1. Clone and configure environment variables

```bash
git clone <repo-url>
cd ralph-ado-manager
cp .env.example .env
# Edit .env and fill in ADO_ORG_URL, ADO_PAT, and LLM_API_KEY
```

### 2. Start everything with one command

```bash
./dev.sh
```

`dev.sh` will:
- Create a Python virtualenv at `backend/.venv` (first run only)
- Install backend Python dependencies from `backend/pyproject.toml`
- Install frontend npm dependencies (first run only)
- Start the FastAPI backend on `http://localhost:8000`
- Start the Vite dev server on `http://localhost:5173`

Press `Ctrl+C` to stop both processes.

### 3. Manual startup (optional)

**Backend only:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn ralph_ado.main:app --reload --host 0.0.0.0 --port 8000
```

**Frontend only:**
```bash
cd frontend
npm install
npm run dev
```

---

## Environment Variables

Copy `.env.example` to `.env` at the repository root and fill in the values below.
The backend reads this file automatically on startup via `python-dotenv`.

| Variable | Required | Description |
|---|---|---|
| `ADO_ORG_URL` | Yes | Azure DevOps organization URL, e.g. `https://dev.azure.com/my-org` |
| `ADO_PAT` | Yes | Personal Access Token with at least Read on Projects and Read/Write on Work Items and Process |
| `LLM_API_KEY` | Yes (AI proposals) | API key for the LLM provider used by the AI engine |
| `LLM_BASE_URL` | No | Base URL for an OpenAI-compatible endpoint (e.g. Azure OpenAI, local Ollama) |
| `LLM_MODEL` | No | Model name to use for AI proposal generation (default: `gpt-4o-mini`) |
| `DATABASE_URL` | No | SQLAlchemy database URL (defaults to `sqlite+aiosqlite:///./ralph_ado.db`) |
| `ADO_PROD_ORG_URL` | No | Production Azure DevOps organization URL (e.g. `https://dev.azure.com/my-prod-org`). Required to use the Promote to Production feature. When omitted, production promotion is silently skipped. |
| `ADO_PROD_PAT` | No | Personal Access Token for the production ADO organization. Required when `ADO_PROD_ORG_URL` is set; needs at least Read on Projects and Read/Write on Work Items and Process. |
| `IAC_GIT_PROJECT` | No | ADO project that owns the target Git repository for IaC PR generation. If omitted, IaC PR creation is silently skipped on apply. |
| `IAC_GIT_REPO` | No | Name of the ADO Git repository where Terraform resource files and draft PRs are created. |
| `IAC_BASE_BRANCH` | No | Base branch that generated IaC PRs target (default: `main`). |
| `INFRA_DIR` | No | Optional path (absolute or relative) to the Terraform working directory used by the backend for IaC operations (defaults to `infra/`). Set via backend `settings.infra_dir` (see `backend/src/ralph_ado/config.py`). |

**Frontend** (`frontend/.env.example`):

| Variable | Required | Description |
|---|---|---|
| `VITE_API_BASE_URL` | No | Backend base URL the browser uses for API calls. Defaults to `/api` (proxied by Vite to `http://localhost:8000` in dev). In production, set to the full backend origin without a trailing slash (e.g. `https://backend.example.com`). |

---

## Running Tests

All tests run fully offline -- LLM calls and ADO API calls are mocked.

### Backend

```bash
cd backend
source .venv/bin/activate   # activate virtualenv if not already active
pytest
```

Run a specific file:
```bash
pytest tests/test_e2e_smoke.py -v
```

### Frontend

```bash
cd frontend
npm run test
```

Watch mode (re-runs on file save):
```bash
npm run test:watch
```

---

## End-to-End Change Set Workflow

This is the full happy path from idea to applied change. There are two first-class entry points
for creating a proposal: a **natural-language prompt** or an **ADO pull request URL**. Both
converge at the review step (step 3) and follow the same approval and apply flow from there.

1. **Configure ADO connection** -- Open the app, go to **ADO Connection** in the sidebar, enter
   your organization URL and PAT, and click **Test Connection** to confirm the backend can reach
   your ADO org.

2. **Create a proposal from a prompt** -- Navigate to **New Change Set**, make sure the
   **Prompt** tab is selected, type a natural-language description of the configuration change
   you want (e.g. "Add a numeric Story Points field to the Scrum process"), select a
   **Target Environment** (`sandbox` or `production`, default `sandbox`), and click
   **Generate Proposal**. The AI engine first retrieves past change sets whose
   `affected_artifacts` overlap with the prompt tokens, then supplements with keyword-matched
   entries, so injected history is structurally relevant rather than merely recent.

   _-- OR --_

2a. **Create a proposal from a PR** -- Navigate to **New Change Set** and click the **From PR**
    tab. Paste a valid ADO pull request URL in the format
    `https://dev.azure.com/{org}/{project}/_git/{repo}/pullrequest/{id}` and click
    **Generate from PR**. The backend fetches the PR title, description, and changed-file list
    from the ADO API and the AI engine drafts a structured Config Change Set with
    `entry_point: pr`. The **Target Environment** selector is also available on this tab.
    Both entry points produce an identical draft object for review.

3. **Review the draft** -- The AI engine returns a structured draft (title, description, change
   payload). Edit any field as needed, then click **Save as Proposed** to persist it in the
   catalog with status `proposed`.

3a. **Edit affected artifacts (optional)** -- In the detail view, an **Affected Artifacts**
    section shows the ADO entity reference names the AI populated (e.g. `Custom.StoryPoints`,
    `Scrum.Epic`). Add new tags using the input field (dot-notation reference names) and remove
    existing ones with the X button. Changes are persisted immediately. Keeping artifact tags
    accurate improves catalog search precision and the quality of AI-injected history on future
    proposals.

4. **Browse the catalog** -- Open **Change Catalog** to see all change sets. Use the search bar,
   status filter, **Entry Point** dropdown (All / Prompt / PR), or **Filter by artifact** text
   input to narrow results. All filters apply together; click **Refresh** to re-apply the active
   filter set. Click a row to open the detail view.

5. **Approve** -- In the detail view, click **Approve**. The status transitions to `approved`.

5a. **Preview IaC Plan (optional)** -- Before applying, click **Preview IaC Plan** in the
    detail view. The backend runs `terraform plan` against the `infra/` directory using the
    change set payload as tfvars and streams the plan output back to the UI. Review the IaC
    diff to confirm the intended change before clicking Apply. This step is optional and requires Terraform to be installed on the server; the backend runs `terraform init` automatically as part of the operation.

5b. **Apply IaC via backend (optional)** -- In the detail view, click **Apply IaC** to call
    `POST /change-sets/{id}/terraform-apply`. The change set must be in `approved` status.
    The backend runs `terraform init` and then `terraform apply -auto-approve` inside the
    `infra/` directory using tfvars derived from the change set payload. The apply result is
    recorded in `change_payload["terraform_apply_result"]` on the change set record as an
    object with the keys: `success`, `exit_code`, `stdout`, and `stderr`. The UI displays the
    apply output; the change set status transitions to `applied` on success. Requires Terraform
    to be installed on the server; `terraform init` is run automatically before apply.

5c. **Import existing ADO resource into Terraform state (optional)** -- If an ADO resource
    already exists outside Terraform management, click **Import to Terraform State** in the
    detail view to call `POST /change-sets/{id}/terraform-import`. The backend derives a
    Terraform resource address and an ADO resource ID from the change set payload fields
    (`terraform_resource_address`, `terraform_resource_id`) and runs `terraform init` then
    `terraform import <address> <id>`. The import result is recorded in
    `change_payload["terraform_import_result"]` as an object with the keys: `success`,
    `exit_code`, `stdout`, and `stderr`. Use this to bring pre-existing ADO resources under
    IaC management before applying future changes.

5d. **Detect configuration drift (optional)** -- Click **Check Drift** in the detail view to
    call `GET /change-sets/{id}/terraform-drift`. The backend runs `terraform init` and then
    `terraform plan -json`, parses the streaming JSON output for `planned_change` messages, and
    returns a structured summary. The API response includes `success`, `has_drift`, and a list
    of `DriftResource` objects (each with `address`, `action`, `before`, and `after`); an
    `error` field is present in the API response when `success` is false. The parsed drift
    summary is also persisted to `change_payload["terraform_drift_result"]` as an object with
    `success`, `has_drift`, and `resources` (the persisted record does not include an `error`
    field). When `has_drift` is false the deployed state matches the IaC definition.

6. **Apply to sandbox** -- Click **Apply**. The backend calls the ADO REST API to create or
   update the resource in the target org. If `target_environment` is `sandbox`, it uses
   `ADO_ORG_URL`; if `production`, it uses `ADO_PROD_ORG_URL`. If `IAC_GIT_PROJECT` and
   `IAC_GIT_REPO` are configured, the backend also commits the corresponding Terraform
   resource file to a feature branch and opens a draft pull request in that repository; the
   resulting PR URL is recorded on the change set and displayed in the **IaC Pull Request**
   section of the detail view. The API response and any errors are recorded on the change set
   record, and the status transitions to `applied`.

6a. **Promote to Production (optional)** -- For a change set that was applied to sandbox
    (status `applied`, `target_environment: sandbox`), click **Promote to Production** in the
    detail view. The backend calls the ADO REST API against the production organization
    (`ADO_PROD_ORG_URL` / `ADO_PROD_PAT`) to apply the same change. The `promoted_at`
    timestamp and the production apply result are recorded on the change set record, and the
    status transitions to `promoted`. This button is only shown when `ADO_PROD_ORG_URL` is
    configured on the server.

7. **Future proposals benefit from history** -- The next time you generate a proposal, the AI
   engine automatically retrieves relevant past change sets from the catalog and injects them as
   context, so it can build on prior decisions instead of starting from scratch.

8. **Query artifact history** -- To see every change that touched a specific ADO entity, call
   `GET /api/change-sets/by-artifact?artifact=<ref>` directly (e.g.
   `artifact=Custom.StoryPoints`). The endpoint performs a case-insensitive substring match
   against `affected_artifacts` and returns the full history for that artifact, most recently
   created first. This is useful for auditing all changes to a field or work item type over time.

9. **Subscribe to artifact changes** -- Navigate to **Subscriptions** in the sidebar. Enter your
   email or username in the **Subscriber** field, enter an artifact prefix (e.g. `Custom.` to
   watch all custom fields, or `Scrum.Epic` to watch a specific work item type), and click
   **Add Subscription**. When any change set transitions to `proposed` status and its
   `affected_artifacts` list contains at least one entry that starts with your prefix, an
   in-app notification is automatically generated for you.

10. **View your notifications** -- Open the **Notifications** page in the sidebar and enter your
    subscriber identifier. The feed lists recent events in reverse chronological order, showing
    the change set title, the status transition that triggered the notification, and a link to the
    detail view. You can request up to 200 entries at a time. Notifications are generated only
    when a change set moves to `proposed`; no notifications are emitted for changes with no
    matching subscriptions.

10a. **Interested Parties for approvers** -- When reviewing a change set in the detail view, an
     **Interested Parties** section lists every subscriber whose artifact prefix matches one or
     more of the change set's `affected_artifacts`. This gives approvers a curated, non-intrusive
     view of who cares about the change before they click Approve.

---

## Project Structure

```
ralph-ado-manager/
  backend/
    src/
      ralph_ado/
        ado_client.py     -- ADO REST API client (PAT auth, org introspection, apply)
        ai_engine.py      -- LLM integration for proposal generation with history context
        config.py         -- Settings loaded from environment / .env
        database.py       -- SQLAlchemy engine + session factory (SQLite)
        iac_pr_service.py -- Generates a Terraform resource file and opens an ADO Git draft PR on apply
        main.py           -- FastAPI application factory, CORS, router registration
        models/           -- SQLAlchemy ORM models
        routers/          -- FastAPI route handlers (change-sets CRUD + artifact filter + PATCH artifacts, proposals, ado, subscriptions, notifications)
        schemas/          -- Pydantic schemas for request/response validation
        terraform_runner.py -- Runs terraform plan, apply, import, and drift-detection subprocesses; parses plan -json output
    tests/                -- pytest test suite (unit + integration + e2e smoke)
    pyproject.toml        -- Python dependencies and tool configuration
  frontend/
    src/
      api/                -- Typed fetch wrappers for backend endpoints (includes generateFromPr, subscriptions, notifications)
      components/         -- Shared UI components
      pages/              -- Route-level page components (includes NotificationsPage, SubscriptionsPage)
      __tests__/          -- Vitest + Testing Library smoke tests
    package.json
    vite.config.ts
  infra/
    main.tf               -- ADO work item types and custom fields via Terraform
    variables.tf
    outputs.tf
    README.md             -- Terraform setup and usage instructions
  ralph/
    epic.md               -- Current implementation epic
    task-status.json      -- Automated task tracking state
    settings.json         -- Developer model and project settings
  dev.sh                  -- Starts backend + frontend concurrently
  .env.example            -- Template for required environment variables
  requirements.md         -- Product vision and MVP requirements
```

---

## Terraform / IaC (infra/)

The `infra/` directory contains a Terraform module that manages a focused slice of ADO
configuration (work item types and custom fields) via the `microsoft/azuredevops` provider.
See [`infra/README.md`](infra/README.md) for setup, variable reference, CLI usage, and the
full backend-managed operation reference (apply, import, drift detection).

> **Note:** Terraform is only needed if you want to apply IaC changes. The web app and API
> function independently without it.

---

## Terraform Operations

This section covers day-two operations for the `infra/` Terraform module: state management,
importing pre-existing ADO resources, rollback, and scoped applies.

### State File

By default Terraform stores state in `infra/terraform.tfstate` (local backend). This file is
created on the first `terraform apply` and updated on every subsequent apply or import.

- **Never commit `terraform.tfstate`** -- it contains resource IDs and may contain sensitive
  attribute values. The file is already listed in `.gitignore`.
- For shared team use, configure a remote backend (e.g., Azure Blob Storage or Terraform Cloud)
  in `infra/main.tf` before the first apply so state is shared and locked across operators.

**Backup the state file before any destructive operation:**

```bash
docker run --rm \
  -v "$(pwd)/infra":/infra \
  -v "$(pwd)":/backup \
  alpine tar czf /backup/terraform_state_backup.tar.gz -C /infra terraform.tfstate
```

Restore by extracting the archive back into `infra/` before the next apply.

### Importing Existing ADO Resources

If an ADO resource was created outside of Terraform (e.g., via the UI before IaC adoption),
import it into Terraform state so future applies do not try to recreate it.

**Via the web UI (recommended):**

1. Open the change set detail view for a change set whose payload contains
   `terraform_resource_address` (e.g., `azuredevops_workitemtype.config_change_set`) and
   `terraform_resource_id` (the ADO resource GUID or name).
2. Click **Import to Terraform State**. The backend calls `terraform init` then
   `terraform import <address> <id>` and records the result on the change set.
3. Click **Preview IaC Plan** after a successful import to confirm no unintended drift.

**Via the CLI:**

```bash
cd infra/
terraform init
terraform import <resource_address> <ado_resource_id>
# e.g.:
terraform import azuredevops_workitemtype.config_change_set <wit-name>
```

After import, run `terraform plan` to verify the state matches your configuration before the
next apply.

### Rollback Procedure

If a `terraform apply` produces an undesired result:

1. **Restore the pre-apply state file** from a backup (see above).
2. **Re-apply the previous configuration:**
   ```bash
   cd infra/
   terraform apply    # reconciles live ADO resources back to the restored state
   ```
   Alternatively, use the UI's **Apply IaC** button on a change set whose payload matches the
   previous desired configuration.

If no backup is available:

- Use `terraform import` to re-map known resources into a fresh state file, then plan and apply
  the last known-good configuration.
- For fields and work item type associations that were removed, re-run apply with the original
  resource definitions present in the configuration.

> **Note:** Some ADO resource types (e.g., custom processes) cannot be fully restored via the
> API once deleted. Always back up state before a destructive apply or `terraform destroy`.

### Scoped Applies with -target

To apply only a single resource without touching others -- useful when staging a large change
incrementally or recovering from a partially failed apply:

**Via the web UI:**

Set `terraform_target` in the change set payload to the resource address (e.g.,
`azuredevops_workitemtype.config_change_set`) before clicking **Apply IaC**. The backend
passes `-target=<address>` to `terraform apply` automatically.

**Via the CLI:**

```bash
cd infra/
terraform apply -target=azuredevops_workitemtype.config_change_set
```

Use `-target` with care: Terraform may mark dependent resources as tainted or unknown until a
full (untargeted) apply is run. Always follow a targeted apply with a full plan review.

---

## Terraform Operations

This section provides operational guidance for day-two Terraform activities when using the infra/ directory.

### 1. State File

- Default location: `infra/terraform.tfstate` (local backend, created on first `terraform apply`).
- For shared team use, configure a remote backend (e.g., Azure Blob Storage) in `infra/main.tf` before the first apply.
- The state file contains resource IDs and sensitive attribute values; never commit it.
- Backup one-liner using the same Docker volume pattern already shown in the README:

```
docker run --rm \
  -v $(pwd)/infra:/infra \
  -v $(pwd):/backup \
  alpine tar czf /backup/terraform_state_backup.tar.gz -C /infra terraform.tfstate
```

### 2. Importing Existing ADO Resources

- Use the UI's **Import to Terraform State** button (step 5c in the walkthrough) or call the backend endpoint directly (`POST /change-sets/{id}/terraform-import`).
- For manual CLI imports: `terraform import <resource_address> <ado_resource_id>` inside `infra/`.
- The backend derives `<resource_address>` and `<ado_resource_id>` from the change set payload fields `terraform_resource_address` and `terraform_resource_id`.
- After import, run `terraform plan` (or use the UI's **Preview IaC Plan**) to confirm no unintended drift.

### 3. Rollback Procedure

- If a `terraform apply` produces an undesired result:
  1. Restore the pre-apply state file from a backup (see State File section above).
  2. Re-run `terraform apply` with the restored state (it will reconcile live ADO resources back to the recorded state). Or use `POST /change-sets/{id}/terraform-apply` via the UI on an appropriately reverted config change set.
- If the state file was not backed up, use `terraform import` to re-map known resources, then plan and apply the previous desired configuration.
- Note: ADO resource destruction (`terraform destroy`) is irreversible for some resource types; always back up state before a potentially destructive apply.

### 4. Scoped Applies with -target

- To apply only a single resource without affecting others, use the backend's `terraform_target` field on the change set payload. Set `terraform_target` to the Terraform resource address (e.g., `azuredevops_workitemtype.config_change_set`) before clicking **Apply IaC**.
- The backend passes `-target=<address>` to `terraform apply`.
- For CLI usage: `terraform apply -target=<address>` inside `infra/`.
- Use scoped applies when you need to stage a large change set incrementally or recover from a partially failed apply.

### 5. Environment Variables (docker-compose quickstart)

The environment variables reference already includes `INFRA_DIR` and `IAC_BASE_BRANCH`. Verify they are accurate before changing them. `INFRA_DIR` defaults to `infra/` and `IAC_BASE_BRANCH` defaults to `main`.

## Notification and Subscription API

The notification system is backed by four REST endpoints. All paths are relative to the backend
root (proxied under `/api` in the Vite dev setup).

| Method | Path | Key parameters | Description |
|--------|------|---------------|-------------|
| `POST` | `/subscriptions` | body: `{ "subscriber": "<id>", "artifact_prefix": "<prefix>" }` | Create a subscription. Returns 409 if the same subscriber+prefix pair already exists. |
| `GET` | `/subscriptions` | `?subscriber=<id>` | List all subscriptions for a subscriber. |
| `DELETE` | `/subscriptions/{id}` | -- | Remove a subscription by its integer ID. Returns 204. |
| `GET` | `/notifications` | `?subscriber=<id>&limit=<n>` | Fetch up to `limit` (max 200, default 50) recent notifications for a subscriber, newest first. |

Notifications are generated automatically by the backend when a change set transitions to
`proposed` status. A notification row is created for each subscriber whose `artifact_prefix`
matches at least one entry in the change set's `affected_artifacts` list
(prefix matching: `artifact.startswith(prefix)`). No polling or webhook setup is required.

---

## Contributing

- **Backend linting:** `cd backend && .venv/bin/ruff check src/ tests/`
- **Frontend linting:** `cd frontend && npm run lint`
- All changes should include tests and pass the full test suite before merging.
- Use pull requests as the primary contribution mechanism; PRs are also a first-class entry
  point for Config Change Sets in this system.

---

## Production / Docker

Quickstart (production images)

1. Copy environment example and fill in secrets:

   cp .env.example .env

2. Build images:

   docker compose build

3. Run the one-shot database migration service (creates/updates the SQLite schema in the named volume):

   docker compose run --rm migrate

4. Start the stack (backend + frontend):

   docker compose up -d

Alternative single-command flow (build + run migrate then start stack):

   docker compose up --build --abort-on-container-exit --exit-code-from migrate && docker compose up -d

Notes:

- The backend reads configuration from environment variables. The docker-compose file forwards required variables by name; do not hard-code secrets in the compose file. Use a .env file or inject values from the host environment.
- The frontend supports runtime injection of VITE_API_BASE_URL via the container entrypoint (env-config.js)
  - The compose file sets VITE_API_BASE_URL to http://backend:8000 for service-to-service resolution inside the stack.
  - For public deployments, override VITE_API_BASE_URL with the publicly accessible backend URL.
- Volume and ownership:
  - The SQLite database is persisted in the named volume `ralph_data` mounted into /app inside the backend container.
  - On first run a fresh named volume may be owned by root; the `migrate` service performs a chown to ensure the non-root runtime user can write the DB file.

Container restart policy:

- `backend` and `frontend` use `restart: unless-stopped`. The container restarts automatically
  after a crash or after a host reboot, but NOT after an explicit `docker compose stop` or
  `docker compose down`. This means a crashed backend recovers without operator intervention.
- `migrate` uses `restart: "no"` because it is a one-shot initialisation service; it must not
  loop if it exits non-zero.

Operations:

- To inspect logs: `docker compose logs backend` or `docker logs <container>`
- To follow logs in real time: `docker compose logs -f backend`
- To remove the stack and volume: `docker compose down -v`

Migration and rollback guidance:

- **Normal migration (idempotent):** `docker compose run --rm migrate` creates or updates the
  SQLite schema. It is safe to re-run on an existing database; no data is lost.
- **Upgrading to a new image:** back up the volume first (see below), then rebuild and re-run
  migrate before starting the updated stack:
  ```
  docker compose build
  docker compose run --rm migrate
  docker compose up -d
  ```
- **Rollback:** SQLite does not support transactional DDL rollback. To revert to a previous
  image, restore the `ralph_data` volume from a backup taken before the upgrade, then start
  the old image.
- **Backup (one-liner):**
  ```
  docker run --rm \
    -v ralph_data:/data \
    -v $(pwd):/backup \
    alpine tar czf /backup/ralph_data_backup.tar.gz -C /data .
  ```
  The `ralph_data` named volume is the only stateful artifact that needs to be backed up;
  it contains the SQLite database file (`ralph_ado.db`).

---

## CI / GitHub Actions

The repository ships a CI workflow at `.github/workflows/ci.yml`. It runs on every push to any
branch and on pull requests targeting `main`. View run results in the **Actions** tab of the
repository.

The workflow contains three jobs:

| Job | What it does |
|---|---|
| `backend-tests` | Sets up Python 3.11, installs backend dependencies from `backend/pyproject.toml`, and runs `pytest -v --tb=short` inside `backend/`. All LLM and ADO API calls are mocked; no network access is required. |
| `frontend-tests` | Sets up Node 20, runs `npm ci` inside `frontend/`, and runs `npm run test -- --run` (Vitest in single-run mode). |
| `docker-smoke` | Depends on both test jobs. Builds production images with `docker compose build`, runs one-shot migrations with `docker compose run --rm migrate`, starts `backend` and `frontend` with `docker compose up -d`, then probes `http://localhost:8000/health` and `http://localhost:5173` with automatic retries. Tears down with `docker compose down -v` on exit (including failure). |

To reproduce the smoke test locally:

```bash
# 1. Create a minimal .env (real credentials are not needed for a smoke test)
cat > .env <<'ENV'
ADO_ORG_URL=http://example.org
ADO_PAT=placeholder
LLM_API_KEY=placeholder
ENV

# 2. Build and migrate
docker compose build
docker compose run --rm migrate

# 3. Start and probe
docker compose up -d backend frontend
curl --retry 10 --retry-delay 3 --retry-connrefused --fail http://localhost:8000/health
curl --retry 10 --retry-delay 3 --retry-connrefused --fail -o /dev/null -w "%{http_code}" http://localhost:5173

# 4. Tear down
docker compose down -v
```

