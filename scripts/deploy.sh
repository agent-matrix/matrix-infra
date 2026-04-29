#!/usr/bin/env bash

# One-command deployment script for Agent-Matrix infrastructure.
# Usage: ./scripts/deploy.sh [oracle|minikube|docker-compose] [--skip-checks] [--skip-verify]

set -euo pipefail

RED="\033[1;31m"; GREEN="\033[1;32m"; YELLOW="\033[1;33m"; BLUE="\033[1;34m"; BOLD="\033[1m"; NC="\033[0m"
DEPLOYMENT_TYPE=""; SKIP_CHECKS=false; SKIP_VERIFY=false
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

usage() {
  echo "Usage: $0 [oracle|minikube|docker-compose] [OPTIONS]"
  echo ""
  echo "Options:"
  echo "  --skip-checks    Skip pre-flight checks"
  echo "  --skip-verify    Skip post-deployment health checks"
  echo "  --help           Show this help message"
  echo ""
  echo "Examples:"
  echo "  $0 oracle                      # Terraform deploy to Oracle Cloud"
  echo "  $0 docker-compose --skip-checks # Deploy to current VM with Docker Compose"
  echo "  $0 minikube                    # Deploy to MiniKube"
  exit 1
}

banner(){ echo ""; echo "============================================================"; echo "  $1"; echo "============================================================"; echo ""; }
step(){ echo -e "\n${BLUE}▶${NC} ${BOLD}$1${NC}\n"; }
success(){ echo -e "${GREEN}✓${NC} $1"; }
warn(){ echo -e "${YELLOW}⚠${NC} $1"; }
die(){ echo -e "${RED}✗${NC} $1" >&2; exit 1; }

parse_args(){
  while [[ $# -gt 0 ]]; do
    case "$1" in
      oracle|minikube|docker-compose) DEPLOYMENT_TYPE="$1"; shift ;;
      --skip-checks) SKIP_CHECKS=true; shift ;;
      --skip-verify) SKIP_VERIFY=true; shift ;;
      --help|-h) usage ;;
      *) echo "Unknown option: $1"; usage ;;
    esac
  done
  if [ -z "$DEPLOYMENT_TYPE" ]; then
    echo "Select deployment target:"
    echo "  1) oracle          Terraform creates Oracle Cloud infra + cloud-init bootstraps stack"
    echo "  2) docker-compose  Deploy on current VM"
    echo "  3) minikube        Deploy local Kubernetes manifests"
    read -r -p "Choice [1]: " choice
    case "${choice:-1}" in
      1|oracle) DEPLOYMENT_TYPE="oracle" ;;
      2|docker-compose) DEPLOYMENT_TYPE="docker-compose" ;;
      3|minikube) DEPLOYMENT_TYPE="minikube" ;;
      *) usage ;;
    esac
  fi
}

run_preflight_checks(){
  step "Running pre-flight checks..."
  if [ "$SKIP_CHECKS" = true ]; then warn "Skipping pre-flight checks"; return 0; fi
  case "$DEPLOYMENT_TYPE" in
    oracle)
      command -v terraform >/dev/null 2>&1 || die "Terraform is required for Oracle deployment"
      success "Terraform found"
      ;;
    *)
      if [ -x "$SCRIPT_DIR/preflight-check.sh" ]; then "$SCRIPT_DIR/preflight-check.sh" "$DEPLOYMENT_TYPE" || die "Pre-flight checks failed"; fi
      ;;
  esac
  success "Pre-flight checks passed"
}

deploy_oracle(){
  step "Deploying Oracle Cloud infrastructure with Terraform..."
  cd "$PROJECT_ROOT"
  if [ ! -f "$PROJECT_ROOT/infra/oracle/terraform.tfvars" ]; then
    warn "Terraform variables are missing. Starting interactive Oracle configuration."
    bash "$PROJECT_ROOT/scripts/oracle-configure.sh"
  fi
  cd "$PROJECT_ROOT/infra/oracle"
  terraform init || die "terraform init failed"
  terraform apply || die "terraform apply failed"
  terraform output || true
  success "Oracle Terraform deployment complete"
}

deploy_minikube(){
  step "Deploying to MiniKube..."
  cd "$PROJECT_ROOT"
  if ! minikube status >/dev/null 2>&1; then
    minikube start --cpus=4 --memory=8192 || die "Failed to start MiniKube"
  fi
  kubectl create namespace matrix --dry-run=client -o yaml | kubectl apply -f - || die "Failed to create namespace"
  kubectl config set-context --current --namespace=matrix || die "Failed to set context"
  kubectl apply -k platforms/minikube || die "Failed to apply manifests"
  success "MiniKube deployment complete"
}

deploy_docker_compose(){
  step "Deploying with Docker Compose..."
  local compose_dir="$PROJECT_ROOT/platforms/oracle/compose"
  [ -d "$compose_dir" ] || die "Docker Compose directory not found: $compose_dir"
  cd "$compose_dir"
  if [ ! -f .env ]; then
    [ -f .env.example ] || die ".env.example not found"
    cp .env.example .env
    warn "Created .env. Edit platforms/oracle/compose/.env before production use."
  fi
  docker compose pull || true
  docker compose up -d --remove-orphans || die "Failed to start services"
  docker compose ps
  success "Docker Compose deployment complete"
}

run_health_checks(){
  step "Running health checks..."
  if [ "$SKIP_VERIFY" = true ] || [ "$DEPLOYMENT_TYPE" = "oracle" ]; then
    warn "Skipping local health checks for $DEPLOYMENT_TYPE. Use SSH output and cloud-init logs on the VM."
    return 0
  fi
  [ -x "$SCRIPT_DIR/health-check.sh" ] && "$SCRIPT_DIR/health-check.sh" "$DEPLOYMENT_TYPE" || true
}

print_next_steps(){
  banner "Deployment Complete"
  case "$DEPLOYMENT_TYPE" in
    oracle)
      echo "Next steps:"
      echo "  cd infra/oracle && terraform output"
      echo "  ssh ubuntu@<public_ip>"
      echo "  sudo tail -f /var/log/cloud-init-output.log"
      echo "  cd /opt/agent-matrix/matrix-infra/platforms/oracle/compose && docker compose ps"
      ;;
    docker-compose)
      echo "Next steps: cd platforms/oracle/compose && docker compose logs -f"
      ;;
    minikube)
      echo "Next steps: kubectl get pods -n matrix -w"
      ;;
  esac
}

main(){
  parse_args "$@"
  banner "Agent-Matrix Infrastructure Deployment"
  echo "Deployment type: ${BOLD}$DEPLOYMENT_TYPE${NC}"
  run_preflight_checks
  case "$DEPLOYMENT_TYPE" in
    oracle) deploy_oracle ;;
    minikube) deploy_minikube ;;
    docker-compose) deploy_docker_compose ;;
  esac
  run_health_checks
  print_next_steps
  echo -e "${GREEN}${BOLD}Deployment successful!${NC}"
}
main "$@"
