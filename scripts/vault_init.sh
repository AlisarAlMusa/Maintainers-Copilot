#!/bin/sh
# Seeds dev secrets into Vault on every compose start.
# Vault dev mode loses all data on restart, so this runs unconditionally.
#
# The vault-init service reads VAULT_SECRET_* vars from .env (separate from
# Settings field names so the app never reads secrets from .env directly).
# All app secrets reach the API/model-server exclusively via Vault.

set -e

export VAULT_ADDR="${VAULT_ADDR:-http://vault:8200}"
export VAULT_TOKEN="${VAULT_TOKEN:-dev-root-token}"

until vault status > /dev/null 2>&1; do
  echo "vault-init: waiting for Vault..."
  sleep 2
done

echo "vault-init: Vault is ready, seeding secrets..."

# ── Database ─────────────────────────────────────────────────────────────────
vault kv put secret/maintainers-copilot/db \
  database_url="postgresql+asyncpg://${POSTGRES_USER:-postgres}:${POSTGRES_PASSWORD:-postgres}@db:5432/${POSTGRES_DB:-maintainers_copilot}"

# ── Redis ─────────────────────────────────────────────────────────────────────
vault kv put secret/maintainers-copilot/redis \
  redis_url="redis://redis:6379/0"

# ── MinIO / S3 ────────────────────────────────────────────────────────────────
vault kv put secret/maintainers-copilot/minio \
  minio_access_key="${MINIO_ROOT_USER:-minioadmin}" \
  minio_secret_key="${MINIO_ROOT_PASSWORD:-minioadmin}"

# ── JWT ───────────────────────────────────────────────────────────────────────
vault kv put secret/maintainers-copilot/jwt \
  jwt_signing_key="${VAULT_SECRET_JWT_SIGNING_KEY:-change-me-in-production}"

# ── GitHub ────────────────────────────────────────────────────────────────────
vault kv put secret/maintainers-copilot/github \
  github_token="${VAULT_SECRET_GITHUB_TOKEN:-}"

# ── Azure OpenAI ──────────────────────────────────────────────────────────────
# Values are empty by default.  Fill in VAULT_SECRET_AZURE_OPENAI_* in .env for
# local dev, or patch Vault directly:
#   docker exec <vault-container> vault kv patch \
#     secret/maintainers-copilot/azure-openai \
#     azure_openai_api_key=<key> azure_openai_endpoint=<endpoint>
vault kv put secret/maintainers-copilot/azure-openai \
  azure_openai_endpoint="${VAULT_SECRET_AZURE_OPENAI_ENDPOINT:-}" \
  azure_openai_api_key="${VAULT_SECRET_AZURE_OPENAI_API_KEY:-}" \
  azure_openai_api_version="${VAULT_SECRET_AZURE_OPENAI_API_VERSION:-2024-02-01}" \
  azure_openai_chat_deployment="${VAULT_SECRET_AZURE_OPENAI_CHAT_DEPLOYMENT:-}" \
  azure_openai_embedding_deployment="${VAULT_SECRET_AZURE_OPENAI_EMBEDDING_DEPLOYMENT:-}" \
  azure_openai_judge_deployment="${VAULT_SECRET_AZURE_OPENAI_JUDGE_DEPLOYMENT:-}"

echo "vault-init: all secrets written successfully."
