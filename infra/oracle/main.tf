provider "oci" {
  tenancy_ocid     = var.tenancy_ocid
  user_ocid        = var.user_ocid
  fingerprint      = var.fingerprint
  private_key_path = var.private_key_path
  region           = var.region
}

data "oci_identity_availability_domains" "ads" {
  compartment_id = var.tenancy_ocid
}

locals {
  ad_name = var.availability_domain != "" ? var.availability_domain : data.oci_identity_availability_domains.ads.availability_domains[0].name
  common_tags = {
    project = "agent-matrix"
    stage   = "survival"
  }
}

resource "oci_core_vcn" "matrix" {
  compartment_id = var.compartment_ocid
  cidr_block     = "10.88.0.0/16"
  display_name   = "agentmatrix-vcn"
  dns_label      = "matrixvcn"
  freeform_tags  = local.common_tags
}

resource "oci_core_internet_gateway" "matrix" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.matrix.id
  display_name   = "agentmatrix-igw"
  enabled        = true
  freeform_tags  = local.common_tags
}

resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.matrix.id
  display_name   = "agentmatrix-public-rt"

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.matrix.id
  }
  freeform_tags = local.common_tags
}

resource "oci_core_security_list" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.matrix.id
  display_name   = "agentmatrix-public-sl"

  ingress_security_rules {
    protocol = "6"
    source   = var.allowed_ssh_cidr
    tcp_options { min = 22 max = 22 }
  }

  ingress_security_rules {
    protocol = "6"
    source   = "0.0.0.0/0"
    tcp_options { min = 80 max = 80 }
  }

  ingress_security_rules {
    protocol = "6"
    source   = "0.0.0.0/0"
    tcp_options { min = 443 max = 443 }
  }

  egress_security_rules {
    protocol    = "all"
    destination = "0.0.0.0/0"
  }
  freeform_tags = local.common_tags
}

resource "oci_core_subnet" "public" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.matrix.id
  cidr_block                 = "10.88.10.0/24"
  display_name               = "agentmatrix-public-subnet"
  dns_label                  = "matrixpub"
  route_table_id             = oci_core_route_table.public.id
  security_list_ids          = [oci_core_security_list.public.id]
  prohibit_public_ip_on_vnic = false
  freeform_tags              = local.common_tags
}

data "oci_core_images" "ubuntu_arm" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  shape                    = "VM.Standard.A1.Flex"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_instance" "matrix" {
  availability_domain = local.ad_name
  compartment_id      = var.compartment_ocid
  display_name        = var.instance_name
  shape               = "VM.Standard.A1.Flex"
  freeform_tags       = local.common_tags

  shape_config {
    ocpus         = var.ocpus
    memory_in_gbs = var.memory_gbs
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.public.id
    assign_public_ip = true
    display_name     = "agentmatrix-primary-vnic"
    hostname_label   = "agentmatrix"
  }

  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ubuntu_arm.images[0].id
    boot_volume_size_in_gbs = var.boot_volume_gbs
  }

  metadata = {
    ssh_authorized_keys = file(var.ssh_public_key_path)
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      repo_url           = var.repo_url
      repo_branch        = var.repo_branch
      admin_token        = var.admin_token
      hf_token           = var.hf_token
      hf_model           = var.hf_model
      ollabridge_url     = var.ollabridge_url
      ollabridge_api_key = var.ollabridge_api_key
      github_token       = var.github_token
      github_org         = var.github_org
      provider_order     = var.provider_order
    }))
  }
}
