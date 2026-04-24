# Epic: Production Verification, Catalog Search, and Impacted-Party Detection

Summary

This epic defines the next sprint: make the production deployment demonstrably reliable, close the remaining production hardening verification gaps, and substantially improve change-catalog discoverability and automated impact analysis. It advances requirements.md sections 4.3 (catalog discoverability), 4.4 (impacted-party detection), 5.2 (IaC-backed production configuration), and 5.4 (governed promotion flow).

Why this next

The prior epic delivered the End-to-End IaC Promotion and Terraform Apply Hardening work: apply-log and output-json endpoints, -target flag support, frontend log drawer, status badge, CI terraform validate step, and README Terraform Operations. Note: the apply_status field implementation exists in code but remains pending final pytest verification and is currently marked "blocked" in ralph/task-status.json. With apply reliability largely in place, the next highest-value gaps are:

- Verifying production images, compose stack and structured logging end-to-end so teams can deploy outside dev.sh with confidence (unblocks tasks 88, 89, 92 which are implemented but unverified).
- Bootstrapping Terraform state from existing ADO resources (terraform import workflow) so infra state reflects production reality (requirements 5.2 extension).
- Improving change-catalog discoverability with full-text and semantic search so AI-driven reuse and planning can locate prior changes (requirements 4.3).
- Adding automated impacted-party detection so reviewers and approvers see which projects/teams a change set will affect (requirements 4.4).

Goals and acceptance

- A reproducible, documented production smoke-test that builds images, runs the production docker-compose stack, confirms /health, exercises a sample change-set, and tears down cleanly.
- A GET /change-sets/{id}/impacted-parties endpoint (and PATCH override) that returns projects and teams referencing a change set's affected artifacts; results cached in change_payload["impacted_parties"] and surfaced in the frontend.
- A documented terraform-import playbook and backend support for idempotent state bootstrapping of existing ADO artifacts.
- An improved change catalog API supporting full-text search and a lightweight semantic-search index (embeddings or tokenized surface) to power discovery and reuse.
- Tests and CI jobs that build images and run smoke-tests; unit and integration tests for impacted-party detection and catalog search.

Backend work (implementation detail)

- Add endpoints:
  - GET /change-sets/{id}/impacted-parties — reads change set affected_artifacts, scans the ADO org (projects, work item types, fields) and returns matched projects/teams with evidence (path and matching artifact).
  - PATCH /change-sets/{id}/impacted-parties — allow stewards to set or augment the auto-detected list.
  - POST /infra/terraform-import — helper endpoint to orchestrate terraform import operations for a provided mapping file (optional local-run mode).
  - GET /catalog/search — new full-text/semantic search API with simple paging and filters.
- Implement caching for ADO org scans to avoid repeated API hits; surface cache TTL and invalidation when a project metadata change is observed.
- Extend notification fan-out so subscribers are also notified when an impacted-party match is found (prefix or evidence-based match).
- Add a docker-compose-based smoke-test harness that builds images, starts compose, waits for /health, runs a small scripted scenario (create change-set -> call impacted-parties -> assert non-error), and tears down.

Frontend work

- Change-set detail view: add an "Impacted parties" panel (collapsible) that fetches and renders project and team matches plus evidence lines; provide a manual-override UI that PATCHes overrides.
- Notifications UI: show which artifact or impacted-party match triggered the notification.
- Catalog UI: add a search box with full-text filters and a toggle for "semantic" ranking; display snippet hits and allow opening referenced change sets.

Tests and CI

- Backend pytest unit tests mocking ADO queries for impacted-parties and testing PATCH overrides.
- Integration test (CI job) that builds images and runs docker-compose smoke-tests; mark as allowed-to-fail on forks if resource limits are a concern.
- Catalog search tests: unit tests for ranking and end-to-end Vitest for frontend search UX.

Documentation

- README: new "Production Deployment" section with build and run commands, required env vars, volume mount advice for SQLite, recommended reverse-proxy/TLS configuration, and health/liveness probe examples.
- Ops playbook: terraform-import.md describing step-by-step import for ADO resources, common pitfalls, and verification commands.
- Notifications and Catalog docs: describe impacted-party semantics, cache behavior, and API rate-limit considerations.

Scope and task breakdown guidance

This epic is scoped to a single planning cycle and can be decomposed into ~8–15 tasks, for example:
1. Add impacted-parties GET/PATCH backend endpoints + unit tests.
2. Implement ADO org scan and caching layer.
3. Extend notification fan-out and tests.
4. Add frontend impacted-parties panel and override UI + Vitest tests.
5. Implement catalog full-text/semantic search API.
6. Add frontend search UI and tests.
7. Terraform import helper endpoint and ops playbook.
8. Docker-compose smoke-test harness and CI job.
9. README and ops documentation updates.

Which previous work this unblocks or completes

- Verifies and closes blocked tasks 88, 89, and 92 (production Docker hardening and structured logging) by providing smoke-tests and docs.
- Complements the apply-hardening work already delivered (apply-log, output-json, -target support); the apply_status field exists in code but remains pending final pytest verification. This epic makes production deploys and promotion flows verifiable and discoverable.

Deliverables

- Updated ralph/epic.md (this file), new API endpoints, frontend changes, tests, CI smoke-test job, and documentation updates. The epic should provide enough detail to generate task-level work items for engineering and QA teams without further clarification.
