# Next Epic: End-to-End IaC Promotion and Terraform Apply Hardening

Close the last gap in the governed promotion flow (requirements.md sections 5.2 and 5.4): make the Terraform apply path fully operational so an approved Config Change Set can be promoted all the way to production ADO configuration without manual CLI steps. Harden state management, add apply-log visibility in the UI, and document the rollback procedure so platform teams can operate the pipeline safely.

Backend: ensure the terraform-apply endpoint writes a durable apply log (stdout + stderr) back to the change set payload and exposes it via a dedicated GET endpoint; add a terraform output-json endpoint so callers can inspect post-apply resource state; add a polling-friendly apply-status field (idle, running, succeeded, failed) to the change set so the UI can reflect in-progress operations; and extend the TerraformRunner to support -target flags so operators can scope applies to a single resource.

Frontend: add an apply-log drawer to the change set detail view that streams or polls the backend for apply output and renders it in a fixed-width log panel; add a status badge (idle / running / succeeded / failed) next to the Terraform Apply button that updates without a full page reload; and surface the terraform output-json result in a collapsible JSON viewer below the log.

Tests: add backend pytest tests for the apply-log GET endpoint, the output-json endpoint, and the -target flag path; add Vitest tests for the apply-log drawer, the status badge state machine, and the JSON output viewer; and extend the docker-compose smoke test in CI to run a terraform validate step against the infra/ directory (using a stub azuredevops provider) to catch provider schema regressions early.

Documentation: add a Terraform Operations section to README.md covering state file location and backup, how to run terraform import to bring existing ADO resources under management, the rollback procedure (terraform apply from the previous plan or state restore), and guidance on scoped applies using -target; update the docker-compose quickstart to include the INFRA_DIR and IAC_BASE_BRANCH environment variables.

This epic advances requirements.md sections 5.2 (IaC-backed production configuration) and 5.4 (governed promotion flow) and builds directly on the production container images and CI pipeline delivered in the previous epic.
