# Oracle Terraform Survival Deployment

This folder creates the first AgentMatrix survival habitat on Oracle Cloud with Terraform.

It provisions:

- VCN, subnet, route table, internet gateway
- security rules for SSH/HTTP/HTTPS
- Always Free compatible ARM VM (`VM.Standard.A1.Flex`)
- Ubuntu ARM image
- cloud-init bootstrap that installs Docker and starts `platforms/oracle/compose`

## Usage

From repository root:

```bash
make oracle-config
make oracle-plan
make deploy-oracle
```

Or directly:

```bash
cd infra/oracle
terraform init
terraform plan
terraform apply
```

`make oracle-config` interactively writes `terraform.tfvars` and `platforms/oracle/compose/.env`.

## Required Oracle values

- tenancy OCID
- user OCID
- compartment OCID
- API key fingerprint
- private key path
- region
- SSH public key path

## Destroy

```bash
make destroy-oracle
```
