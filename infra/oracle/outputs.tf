output "public_ip" {
  value = oci_core_instance.matrix.public_ip
}

output "ssh_command" {
  value = "ssh ubuntu@${oci_core_instance.matrix.public_ip}"
}

output "survival_stack_path" {
  value = "/opt/agent-matrix/matrix-infra/platforms/oracle/compose"
}
