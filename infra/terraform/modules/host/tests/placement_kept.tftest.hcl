# A VM the master apply placed by fallback (E2.1.Micro, third availability
# domain) keeps that placement when the next plan uses the defaults and a newer
# Ubuntu image exists. Until 1.1.0 that plan replaced the server, and the next
# master apply destroyed it before retrying.

# Each file in this directory holds its own state. Since 1.1.0 an existing VM
# keeps its placement (lifecycle ignore_changes in main.tf), so a run that
# checks where a new VM lands needs a file of its own, without an earlier
# apply (Terraform 1.9 has no per-run state_key).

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


run "a_fallback_vm_is_placed" {
  command = apply
  variables {
    shape                     = "VM.Standard.E2.1.Micro"
    availability_domain_index = 2
  }

  assert {
    condition     = oci_core_instance.server.shape == "VM.Standard.E2.1.Micro" && oci_core_instance.server.availability_domain == "Uocm:US-ASHBURN-AD-3"
    error_message = "The fallback VM must start on E2.1.Micro in the third availability domain."
  }
}

run "a_default_plan_keeps_the_fallback_placement_and_image" {
  command = plan

  override_data {
    target = data.oci_core_images.ubuntu
    values = {
      images = [{ id = "ocid1.image.oc1..ubuntu2404newer" }]
    }
  }

  assert {
    condition     = oci_core_instance.server.shape == "VM.Standard.E2.1.Micro"
    error_message = "A plan with the default shape must keep the running VM's shape."
  }
  assert {
    condition     = oci_core_instance.server.availability_domain == "Uocm:US-ASHBURN-AD-3"
    error_message = "A plan with the default availability domain must keep the running VM's."
  }
  assert {
    condition     = one(oci_core_instance.server.source_details).source_id == "ocid1.image.oc1..ubuntu2404aarch64"
    error_message = "A newer Ubuntu image must not replace the running VM."
  }
  assert {
    condition     = length(oci_core_instance.server.shape_config) == 0
    error_message = "The fixed-shape VM must not gain a shape_config."
  }
}
