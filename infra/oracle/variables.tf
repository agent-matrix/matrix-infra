variable "tenancy_ocid" { type = string }
variable "user_ocid" { type = string }
variable "fingerprint" { type = string }
variable "private_key_path" { type = string }
variable "region" { type = string }
variable "compartment_ocid" { type = string }

variable "availability_domain" {
  type        = string
  default     = ""
  description = "Optional AD name. Empty means use first AD in the compartment."
}

variable "ssh_public_key_path" {
  type        = string
  description = "Path to SSH public key allowed to access the VM."
}

variable "instance_name" { type = string default = "agentmatrix-survival" }
variable "ocpus" { type = number default = 2 }
variable "memory_gbs" { type = number default = 12 }
variable "boot_volume_gbs" { type = number default = 80 }
variable "allowed_ssh_cidr" { type = string default = "0.0.0.0/0" }
variable "repo_url" { type = string default = "https://github.com/agent-matrix/matrix-infra.git" }
variable "repo_branch" { type = string default = "main" }
variable "admin_token" { type = string sensitive = true }
variable "hf_token" { type = string default = "" sensitive = true }
variable "hf_model" { type = string default = "mistralai/Mistral-7B-Instruct-v0.2" }
variable "ollabridge_url" { type = string default = "" }
variable "ollabridge_api_key" { type = string default = "" sensitive = true }
variable "github_token" { type = string default = "" sensitive = true }
variable "github_org" { type = string default = "agent-matrix" }
variable "provider_order" { type = string default = "ollabridge,huggingface" }
