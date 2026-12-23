# One always-free VM whose only job is running the matchmaking container, in
# its own public subnet. Ampere A1 by default; the always-free AMD micro shape
# is the fallback when Oracle has no free A1 capacity.

locals {
  shape     = var.shape
  flexible  = endswith(var.shape, ".Flex")
  ads       = data.oci_identity_availability_domains.all.availability_domains
  vcn_cidr  = "10.71.0.0/16"
  subnet    = "10.71.1.0/24"
  container = "${var.name}-server"
  relay     = var.relay_port_range
}

data "oci_identity_availability_domains" "all" {
  compartment_id = var.compartment_ocid
}

data "oci_core_images" "ubuntu" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  shape                    = local.shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_vcn" "main" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = [local.vcn_cidr]
  display_name   = "${var.name}-vcn"
}

resource "oci_core_internet_gateway" "main" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.main.id
  display_name   = "${var.name}-igw"
  enabled        = true
}

resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.main.id
  display_name   = "${var.name}-public"
  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.main.id
  }
}

resource "oci_core_security_list" "server" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.main.id
  display_name   = "${var.name}-server"

  lifecycle {
    precondition {
      condition     = var.server_port < local.relay.first || var.server_port > local.relay.last
      error_message = "server_port must not be inside relay_port_range."
    }
  }

  egress_security_rules {
    destination = "0.0.0.0/0"
    protocol    = "all"
  }

  # Matchmaking: UDP from anywhere, only on the server port.
  ingress_security_rules {
    protocol    = "17"
    source      = "0.0.0.0/0"
    description = "Vector War matchmaking"
    udp_options {
      min = var.server_port
      max = var.server_port
    }
  }

  # Relay: UDP from anywhere, only on the relay range.
  ingress_security_rules {
    protocol    = "17"
    source      = "0.0.0.0/0"
    description = "Vector War relay"
    udp_options {
      min = local.relay.first
      max = local.relay.last
    }
  }

  # Administration: key-only SSH from the explicitly configured CIDR.
  ingress_security_rules {
    protocol    = "6"
    source      = var.admin_cidr
    description = "SSH from the maintainer"
    tcp_options {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_subnet" "public" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.main.id
  cidr_block                 = local.subnet
  display_name               = "${var.name}-public"
  route_table_id             = oci_core_route_table.public.id
  security_list_ids          = [oci_core_security_list.server.id]
  prohibit_public_ip_on_vnic = false
}

data "cloudinit_config" "server" {
  gzip          = false
  base64_encode = true

  part {
    filename     = "server.yaml"
    content_type = "text/cloud-config"
    content = templatefile("${path.module}/server.cloud-init.yaml.tftpl", {
      image       = var.container_image
      port        = var.server_port
      relay_first = local.relay.first
      relay_last  = local.relay.last
      container   = local.container
    })
  }

  dynamic "part" {
    for_each = var.extra_cloud_init
    content {
      filename     = part.value.filename
      content_type = "text/cloud-config"
      merge_type   = "list(append)+dict(no_replace,recurse_list)+str()"
      content      = part.value.content
    }
  }
}

resource "oci_core_instance" "server" {
  compartment_id      = var.compartment_ocid
  availability_domain = local.ads[var.availability_domain_index % length(local.ads)].name
  display_name        = var.name
  shape               = local.shape

  # Only flexible shapes take a size; E2.1.Micro is fixed at 1/8 OCPU, 1 GB.
  dynamic "shape_config" {
    for_each = local.flexible ? [1] : []
    content {
      ocpus         = var.ocpus
      memory_in_gbs = var.memory_gbs
    }
  }

  source_details {
    source_type = "image"
    source_id   = data.oci_core_images.ubuntu.images[0].id
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.public.id
    assign_public_ip = true
  }

  metadata = {
    ssh_authorized_keys = var.ssh_public_key
    # User data carries secrets (the DuckDNS token). Sensitive keeps plans,
    # which would otherwise print it in base64, from leaking it into CI logs.
    user_data = sensitive(data.cloudinit_config.server.rendered)
  }

  # Placement is chosen once, when the VM is created. The master apply tries
  # A1 then E2.1.Micro in each availability domain until one has capacity, so
  # the running VM may not match the defaults; and the Ubuntu image is the
  # newest one at every plan. Until 1.1.0 either difference made every later
  # plan replace the server, and every master apply destroyed it before
  # retrying. A replacement for another reason (a new container image) still
  # takes the current shape, domain and image.
  lifecycle {
    ignore_changes = [
      availability_domain,
      shape,
      shape_config,
      source_details[0].source_id,
    ]
  }
}
