# infra/ -- Terraform module for ADO Manager

This module manages a narrow slice of Azure DevOps configuration using the
[`microsoft/azuredevops`](https://registry.terraform.io/providers/microsoft/azuredevops/latest/docs)
Terraform provider.

## What it manages

| Resource | Description |
|---|---|
| `azuredevops_process.ado_manager` | An inherited process based on the configured base template |
| `azuredevops_workitemtype.config_change_set` | Custom "Config Change Set" work item type |
| `azuredevops_field.change_payload` | Custom "Change Payload" text field |
| `azuredevops_workitemtype_field.change_payload_on_ccs` | Attaches the field to the WIT |

Data sources are used to look up the existing project and base process -- those
are never created or destroyed by this module.

## Prerequisites

- **Terraform >= 1.5** -- [install docs](https://developer.hashicorp.com/terraform/install)
- **Azure DevOps Personal Access Token** with the following scopes:
  - `vso.process_manage` (Process -- Read and Manage)
  - `vso.project` (Project -- Read)
- A sandbox ADO organization to target (do NOT point this at production until
  the module and process have been reviewed and approved).

## Setup

1. Copy the example vars file and fill in your values:

   ```sh
   cp terraform.tfvars.example terraform.tfvars
   # edit terraform.tfvars -- never commit this file
   ```

2. Initialise the provider:

   ```sh
   terraform init
   ```

## Plan (dry run)

```sh
terraform plan
```

Review the output. No changes are applied yet.

## Apply

> **WARNING**: `terraform apply` will create or modify live ADO resources.
> Always target a sandbox organization first. Do not run against your
> production ADO organization without steward review and approval.

```sh
terraform apply
```

Type `yes` when prompted to confirm.

## Destroy

```sh
terraform destroy
```

This removes the managed process, work item type, and field from the
ADO organization. The target project itself is never deleted (it is only
read via a data source).

## State management

By default Terraform stores state in `terraform.tfstate` locally. For
team use, configure a remote backend (e.g., Azure Blob Storage) before
running `apply` against a shared environment.

## Environment variable alternative

Instead of a `terraform.tfvars` file you can export the ADO credentials
as environment variables and omit the sensitive values from the tfvars:

```sh
export TF_VAR_ado_org_url="https://dev.azure.com/your-org"
export TF_VAR_ado_personal_access_token="your-pat"
```

## Backend-managed Terraform operations

The ADO Manager backend can drive Terraform operations directly through the API, so the UI
can trigger plan, apply, import, and drift-detection without requiring local CLI access.
All operations target the `infra/` directory (or the directory set by the `INFRA_DIR` environment
variable on the server; this maps to the backend setting `settings.infra_dir` in `config.py`).

> **Prerequisite**: Terraform must be installed on the server hosting the backend. All backend-driven Terraform operations (plan, apply, import, and drift detection) run `terraform init` automatically before their main command. The backend must have write access to the working directory and access to valid credentials (either a `terraform.tfvars` file or environment variables such as `TF_VAR_*`).

### Apply via API

**Endpoint**: `POST /change-sets/{id}/terraform-apply`

- The change set must be in `approved` status.
- The backend runs `terraform init` then `terraform apply -auto-approve` using tfvars
  derived from the change set payload.
- The apply result is recorded in `change_payload["terraform_apply_result"]` as an object with the keys `success`, `exit_code`, `stdout`, and `stderr`. When `success` is `true` the change set status transitions to `applied`; when `success` is `false` the status remains `approved` so stewards can investigate and retry.

**Required permissions**: the PAT used by the backend (`ADO_PAT`) must have
`vso.process_manage` and `vso.project` scopes (same as the CLI prerequisites above).

**Environment variables** (set on the server, not in `.env.example` tfvars):

| Variable | Description |
|---|---|
| `INFRA_DIR` | Absolute path to the Terraform working directory. Defaults to `infra/` relative to the repo root. Recognized by the backend as `settings.infra_dir` (see `backend/src/ralph_ado/config.py`). |

### Import existing resource into Terraform state

**Endpoint**: `POST /change-sets/{id}/terraform-import`

Brings an ADO resource that already exists into Terraform state management. The backend
derives the import target from the change set payload:

| Payload field | Description |
|---|---|
| `terraform_resource_address` | Full Terraform address, e.g. `azuredevops_workitemtype.my_wit` |
| `terraform_resource_id` | The ADO resource identifier used by the provider (format varies by resource type) |

- Runs `terraform init` then `terraform import <address> <id>`.
- The import result is recorded in `change_payload["terraform_import_result"]` as an object with the keys `success`, `exit_code`, `stdout`, and `stderr`.
- Returns 422 if `terraform_resource_address` or `terraform_resource_id` are missing from the payload.

### Drift detection

**Endpoint**: `GET /change-sets/{id}/terraform-drift`

Compares Terraform state against the live ADO organization and reports differences.

- Runs `terraform plan -json` and parses the structured output.
- Response shape:

```json
{
  "success": true,
  "has_drift": true,
  "resources": [
    {
      "address": "azuredevops_workitemtype.config_change_set",
      "action": "update",
      "before": { "name": "OldName" },
      "after":  { "name": "NewName" }
    }
  ],
  "error": null
}
```

- `has_drift` is `true` when at least one resource has a planned action other than `no-op`.
- The API response includes an `error` field when `success` is `false` containing Terraform's stderr. The parsed drift summary is also persisted to `change_payload["terraform_drift_result"]` as an object with the keys `success`, `has_drift`, and `resources` (the persisted record does not include an `error` field).
