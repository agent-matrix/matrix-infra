#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_DIR="$ROOT_DIR/platforms/oracle/compose"
if ! command -v docker >/dev/null 2>&1; then echo "ERROR: docker is required" >&2; exit 1; fi
if ! docker compose version >/dev/null 2>&1; then echo "ERROR: docker compose plugin is required" >&2; exit 1; fi
if [ -d "$COMPOSE_DIR" ]; then
  echo "[build] Pulling survival stack images..."
  (cd "$COMPOSE_DIR" && docker compose pull || true)
fi
echo "[build] Complete. Use make deploy-oracle or make deploy-docker-compose next."
