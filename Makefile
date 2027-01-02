##
## Matrix-Infra — reference deployment for the Agent-Matrix alive system
##
## Targets support reproducible, auditable workflows.
## Use `make help` to discover commands.
##

SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

CLONE_DIR ?= builds

# --- Internal Python Script for Linting ---
define LINT_SCRIPT
import glob, sys, yaml
paths = glob.glob('apps/**/*.yaml', recursive=True) + glob.glob('platforms/**/*.yaml', recursive=True)
bad = 0
for p in paths:
    with open(p, 'r', encoding='utf-8') as f:
        try:
            list(yaml.safe_load_all(f))
        except Exception as e:
            bad += 1
            print(f"YAML error in {p}: {e}")
print("OK" if bad==0 else f"FAILED: {bad} files")
sys.exit(0 if bad==0 else 1)
endef
export LINT_SCRIPT

.PHONY: help build build-compose install install-minikube install-oracle deploy deploy-oracle oracle-config oracle-init oracle-plan destroy-oracle output-oracle deploy-minikube deploy-docker-compose preflight health-check generate-secrets docs-serve docs-build lint

help: ## Show a Matrix-style command reference
	@echo "\n🧬  Matrix-Infra — Alive System Infrastructure"
	@echo "======================================================="
	@echo "Purpose: reproducible infrastructure to run governed, long-lived AI systems."
	@echo "Scope:   Oracle Terraform + Docker Compose + Kubernetes overlays + local dev."
	@echo "\nCommands:"
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z0-9_.-]+:.*##/ {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo "\nSurvival-mode quick start:"
	@echo "  make oracle-config       # interactive OCI + secrets generation"
	@echo "  make oracle-plan         # preview Oracle resources"
	@echo "  make deploy-oracle       # Terraform deploy + cloud-init bootstrap"
	@echo "\nLocal/legacy examples:"
	@echo "  make deploy-docker-compose"
	@echo "  make deploy-minikube"
	@echo "  make health-check"
	@echo ""

build: ## Build/pull all container images needed by the platform
	@CLONE_DIR="$(CLONE_DIR)" bash scripts/build_all.sh

build-compose: ## Pull Docker Compose images for the Oracle survival stack
	@cd platforms/oracle/compose && docker compose pull || true

install: ## Interactive installer (choose MiniKube or Oracle Compose)
	@bash scripts/install.sh

install-minikube: ## Validate deps, start MiniKube if needed, deploy manifests
	@bash scripts/setup_minikube.sh

install-oracle: ## Deploy services on an existing Oracle VM (Docker Compose only)
	@cd platforms/oracle/compose && docker compose pull && docker compose up -d

deploy: ## One-command deployment selector; supports Oracle Terraform
	@bash scripts/deploy.sh

oracle-config: ## Interactive generation of Oracle Terraform variables and runtime .env
	@bash scripts/oracle-configure.sh

oracle-init: ## Initialize Terraform for Oracle Cloud
	@cd infra/oracle && terraform init

oracle-plan: ## Show Terraform plan for Oracle Cloud survival infrastructure
	@test -f infra/oracle/terraform.tfvars || (echo "Missing infra/oracle/terraform.tfvars. Run: make oracle-config" && exit 1)
	@cd infra/oracle && terraform init && terraform plan

deploy-oracle: ## Create/update Oracle infrastructure with Terraform and bootstrap survival stack
	@test -f infra/oracle/terraform.tfvars || (echo "Missing infra/oracle/terraform.tfvars. Run: make oracle-config" && exit 1)
	@cd infra/oracle && terraform init && terraform apply
	@cd infra/oracle && terraform output

destroy-oracle: ## Destroy Oracle infrastructure created by Terraform
	@test -f infra/oracle/terraform.tfvars || (echo "Missing infra/oracle/terraform.tfvars. Run: make oracle-config" && exit 1)
	@cd infra/oracle && terraform destroy

output-oracle: ## Print Oracle Terraform outputs
	@cd infra/oracle && terraform output

deploy-minikube: ## One-command deployment to MiniKube with checks
	@bash scripts/deploy.sh minikube

deploy-docker-compose: ## One-command deployment to Docker Compose with checks
	@bash scripts/deploy.sh docker-compose

preflight: ## Run pre-flight environment checks
	@bash scripts/preflight-check.sh

health-check: ## Run health checks on deployed services
	@bash scripts/health-check.sh

generate-secrets: ## Generate production-ready secrets
	@bash scripts/generate-secrets.sh secrets.env

docs-serve: ## Serve documentation locally (requires mkdocs)
	@mkdocs serve

docs-build: ## Build the static docs site into ./site (requires mkdocs)
	@mkdocs build --strict

lint: ## Lightweight checks for YAML formatting and obvious manifest issues
	@echo "Running basic lint checks…"
	@python3 -c "$$LINT_SCRIPT"

.PHONY: living-matrix
living-matrix: ## Run the offline LM-001 fixture in disposable Linux network namespaces
	@python3 -I -S -B scripts/living_matrix_profile.py
