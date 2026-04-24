variable "ado_org_url" {
  type        = string
  description = "Full Azure DevOps organization URL, e.g. https://dev.azure.com/myorg"
}

variable "ado_personal_access_token" {
  type        = string
  sensitive   = true
  description = "Personal Access Token with Process (Read & Manage) and Project (Read) permissions."
}

variable "ado_project_name" {
  type        = string
  description = "Name of the existing ADO project to target."
}

variable "process_template_name" {
  type        = string
  default     = "Agile"
  description = "Name of the base process template used by the target project."
}
