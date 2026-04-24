# ---------------------------------------------------------------------------
# Data sources -- read existing ADO structures; nothing is created here.
# ---------------------------------------------------------------------------

data "azuredevops_project" "target" {
  name = var.ado_project_name
}

# Look up the inherited process that the target project uses so we can attach
# our custom work item type and field to it.
data "azuredevops_workitemtrackingprocess_processes" "all" {}

locals {
  base_process = [for p in data.azuredevops_workitemtrackingprocess_processes.all.processes : p if p.name == var.process_template_name][0]
}

# ---------------------------------------------------------------------------
# Custom process -- we inherit from the base process so we can add resources
# without touching the built-in template directly.
# ---------------------------------------------------------------------------

resource "azuredevops_workitemtrackingprocess_process" "ado_manager" {
  name        = "ADO Manager Process"
  description = "Inherited process managed by ADO Manager Terraform module."
  parent_process_type_id = local.base_process.id
  is_default  = false
}

# ---------------------------------------------------------------------------
# Custom work item type
# ---------------------------------------------------------------------------

resource "azuredevops_workitemtrackingprocess_workitemtype" "config_change_set" {
  process_id  = azuredevops_workitemtrackingprocess_process.ado_manager.id
  name        = "Config Change Set"
  description = "Tracks a single ADO configuration change from proposal through approval to apply."
  color       = "#0078D4"
  icon        = "icon_clipboard"
}

# ---------------------------------------------------------------------------
# Custom field -- stores the JSON change payload
# ---------------------------------------------------------------------------

resource "azuredevops_workitemtrackingprocess_field" "change_payload_on_ccs" {
  process_id = azuredevops_workitemtrackingprocess_process.ado_manager.id
  field_id = "Custom.ChangePayload"
  work_item_type_id = azuredevops_workitemtrackingprocess_workitemtype.config_change_set.id
  required = false

  depends_on = [
    azuredevops_workitemtrackingprocess_workitemtype.config_change_set,
  ]
}
