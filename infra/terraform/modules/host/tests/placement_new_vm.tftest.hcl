# Where a new VM lands: the fallback shape (a plan, so no state yet), then a
# chosen availability domain.
# Each file in this directory holds its own state. Since 1.1.0 an existing VM
# keeps its placement (lifecycle ignore_changes in main.tf), so a run that
# checks where a new VM lands needs a file of its own, without an earlier
# apply (Terraform 1.9 has no per-run state_key). Moved from host.tftest.hcl.

mock_provider "oci" {
  mock_data "oci_identity_availability_domains" {
    defaults = {
      availability_domains = [
        { name = "Uocm:US-ASHBURN-AD-1" },
        { name = "Uocm:US-ASHBURN-AD-2" },
        { name = "Uocm:US-ASHBURN-AD-3" },
      ]
    }
  }
  mock_data "oci_core_images" {
    defaults = {
      images = [{ id = "ocid1.image.oc1..ubuntu2404aarch64" }]
    }
  }
  mock_resource "oci_core_instance" {
    defaults = {
      public_ip = "192.0.2.10"
    }
  }
}

variables {
  compartment_ocid = "ocid1.tenancy.oc1..test"
  container_image  = "ghcr.io/irregularthanis/ggpo-matchmaking@sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
  admin_cidr       = "203.0.113.7/32"
  ssh_public_key   = "ssh-ed25519 AAAATEST test@example"
  extra_cloud_init = [{ filename = "extra.yaml", content = "#cloud-config\nruncmd:\n  - echo extra-part-marker\n" }]
}


run "amd_micro_fallback_has_no_flexible_size" {
  command = plan
  variables {
    shape = "VM.Standard.E2.1.Micro"
  }

  assert {
    condition     = oci_core_instance.server.shape == "VM.Standard.E2.1.Micro"
    error_message = "The fallback must use the always-free AMD micro shape."
  }
  assert {
    condition     = length(oci_core_instance.server.shape_config) == 0
    error_message = "A fixed shape must not get a shape_config block."
  }
  assert {
    condition     = strcontains(base64decode(oci_core_instance.server.metadata["user_data"]), var.container_image)
    error_message = "The fallback runs the same multi-arch image."
  }
}

run "launches_in_the_chosen_availability_domain" {
  command = apply
  variables {
    availability_domain_index = 2
  }

  assert {
    condition     = oci_core_instance.server.availability_domain == "Uocm:US-ASHBURN-AD-3"
    error_message = "availability_domain_index must select that availability domain."
  }
}
