output "project_id" {
  description = "The Azure DevOps project ID for the target project."
  value       = data.azuredevops_project.target.id
}

output "process_id" {
  description = "The ID of the ADO Manager inherited process."
  value       = azuredevops_workitemtrackingprocess_process.ado_manager.id
}

output "wit_id" {
  description = "The ID of the custom Config Change Set work item type."
  value       = azuredevops_workitemtrackingprocess_workitemtype.config_change_set.id
}

output "change_payload_field_id" {
  description = "The reference name / ID of the custom Change Payload field."
  value       = azuredevops_workitemtrackingprocess_field.change_payload_on_ccs.id
}
