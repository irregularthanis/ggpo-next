# Vector War matchmaking server. Matching merges to master apply it through
# the Infrastructure workflow (owner pull requests get a real plan); manual
# apply, plan and destroy run through the Deploy matchmaking server workflow.
# Unit tests use mocked providers (see infra/terraform/README.md).

module "duckdns" {
  source    = "../../modules/duckdns"
  subdomain = var.duckdns_subdomain
  token     = var.duckdns_token
}

module "host" {
  source                    = "../../modules/host"
  compartment_ocid          = var.compartment_ocid
  container_image           = var.container_image
  server_port               = var.server_port
  relay_port_range          = var.relay_port_range
  shape                     = var.shape
  availability_domain_index = var.availability_domain_index
  admin_cidr                = var.admin_cidr
  ssh_public_key            = var.ssh_public_key
  extra_cloud_init          = [module.duckdns.cloud_init_part]
}
