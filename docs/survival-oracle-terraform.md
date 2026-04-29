# Survival Mode: Oracle Terraform Deployment

This is the first-stage deployment path for AgentMatrix survival mode.

## Goal

Create a free-tier-friendly Oracle Cloud habitat that runs the lightweight AgentMatrix control plane and routes LLM work to OllaBridge/HomePilot and Hugging Face instead of hosting large models on the VM.

## Flow

```text
make deploy
  -> choose oracle
  -> scripts/oracle-configure.sh writes infra/oracle/terraform.tfvars
  -> Terraform creates VCN, subnet, firewall, and ARM VM
  -> cloud-init installs Docker
  -> cloud-init clones matrix-infra
  -> Docker Compose starts the survival services
```

## Commands

```bash
make oracle-config
make oracle-plan
make deploy-oracle
```

Or interactive:

```bash
make deploy
```

## What runs on Oracle

- Docker
- Matrix AI / MatrixLLM-compatible provider layer
- Matrix Guardian
- optional local Ollama service for small models

## What does not run on Oracle

- large LLMs
- GPU workloads
- marketplace workloads

## LLM routing

The Compose environment supports:

```env
PROVIDER_ORDER=ollabridge,huggingface,ollama
OLLABRIDGE_URL=https://...
OLLABRIDGE_API_KEY=...
HF_TOKEN=...
HF_MODEL=mistralai/Mistral-7B-Instruct-v0.2
```

Recommended survival order:

```text
OllaBridge / HomePilot first
Hugging Face free inference second
local Ollama last for small fallback tasks
```

## Destroy

```bash
make destroy-oracle
```
