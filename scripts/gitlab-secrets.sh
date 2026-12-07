#!/usr/bin/env bash
# =============================================================================
# scripts/gitlab-secrets.sh — generate Secrets + the Garage config ConfigMap
# that GitLab and its external dependencies need. Idempotent, safe to re-run.
#   - gitlab-postgres-password / gitlab-redis-password: create-if-missing
#     (consumed at first DB init; overwriting would break a live deployment).
#   - garage-config ConfigMap (rpc_secret + admin_token): create-if-missing.
# Object-storage Secrets (gitlab-object-storage, gitlab-object-storage-s3cmd,
# gitlab-registry-storage) are created AFTER Garage provisions its API key —
# see scripts/gitlab-garage-init.sh.
# Secrets live only in OpenShift — never in git, progress files, or logs.
# Usage: scripts/gitlab-secrets.sh [namespace]
# =============================================================================
set -euo pipefail

NS="${1:-gitlab-system}"

if ! oc get namespace "$NS" >/dev/null 2>&1; then
  echo "namespace '$NS' does not exist — apply deploy/gitlab/operator first" >&2
  exit 2
fi

rand() { openssl rand -hex 24; }
rand_hex32() { openssl rand -hex 32; }

create_if_missing() { # name key value
  if oc -n "$NS" get secret "$1" >/dev/null 2>&1; then
    echo "secret $1: exists (keeping)"
  else
    oc -n "$NS" create secret generic "$1" --from-literal="$2=$3" >/dev/null
    echo "secret $1: created"
  fi
}

create_if_missing gitlab-postgres-password password "$(rand)"
create_if_missing gitlab-redis-password    password "$(rand)"

# --- Garage config (garage.toml) — create-if-missing --------------------------
if oc -n "$NS" get configmap garage-config >/dev/null 2>&1; then
  echo "configmap garage-config: exists (keeping)"
else
  RPC_SECRET="$(rand_hex32)"
  ADMIN_TOKEN="$(rand_hex32)"
  cat <<EOF | oc -n "$NS" create configmap garage-config --from-file=garage.toml=/dev/stdin >/dev/null
metadata_dir = "/var/lib/garage/meta"
data_dir = "/var/lib/garage/data"
db_engine = "lmdb"

replication_factor = 1
rpc_bind_addr = "[::]:3901"
rpc_secret = "${RPC_SECRET}"

[s3_api]
api_bind_addr = "[::]:3900"
s3_region = "garage"
root_domain = ".s3.garage"

[s3_web]
bind_addr = "[::]:3902"
root_domain = ".web.garage"

[admin]
api_bind_addr = "[::]:3903"
admin_token = "${ADMIN_TOKEN}"
EOF
  echo "configmap garage-config: created"
fi

echo "done."
