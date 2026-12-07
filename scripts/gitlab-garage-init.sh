#!/usr/bin/env bash
# =============================================================================
# scripts/gitlab-garage-init.sh — one-time (idempotent) Garage bootstrap:
#   1. wait for the Garage pod
#   2. apply a single-node layout
#   3. create GitLab's documented buckets
#   4. create/ensure the gitlab-app-key API key with read/write on all buckets
#   5. (re)create the object-storage Secrets consumed by the GitLab CR:
#        gitlab-object-storage         (fog/aws yaml, key: config)
#        gitlab-object-storage-s3cmd   (s3cmd ini,   key: config — toolbox backups)
#        gitlab-registry-storage       (registry s3, key: config)
# Usage: scripts/gitlab-garage-init.sh [namespace]
# =============================================================================
set -euo pipefail

NS="${1:-gitlab-system}"
CFG="/etc/garage/garage.toml"
EP="garage.${NS}.svc.cluster.local:3900"

BUCKETS=(git-lfs gitlab-agent-plan-content gitlab-artifacts gitlab-backups
         gitlab-ci-catalog-bundles gitlab-ci-secure-files gitlab-dependency-proxy
         gitlab-duo-session-capsules gitlab-mr-diffs gitlab-packages
         gitlab-pages gitlab-terraform-state gitlab-uploads registry
         runner-cache tmp)

gexec() { # run garage CLI inside the garage pod
  local pod
  pod="$(oc -n "$NS" get pods -l app=garage -o jsonpath='{.items[0].metadata.name}')"
  oc -n "$NS" exec "$pod" -c garage -- /garage -c "$CFG" "$@"
}

echo "waiting for garage pod to be Running..."
oc -n "$NS" wait --for=jsonpath='{.status.phase}'=Running --timeout=300s pod -l app=garage >/dev/null
sleep 5

# --- 1. single-node layout -----------------------------------------------------
echo "checking garage layout..."
NODE_ID="$(gexec status 2>/dev/null | awk '$1 ~ /^[0-9a-f]{16}$/ {print $1; exit}')"
if [[ -z "$NODE_ID" ]]; then
  echo "ERROR: could not parse a garage node ID from 'garage status'" >&2
  gexec status >&2 || true
  exit 1
fi
if gexec layout show 2>/dev/null | grep -q "$NODE_ID"; then
  echo "layout: already assigned (node ${NODE_ID:0:8}...)"
else
  gexec layout assign -z gitlab -c 50G "$NODE_ID" >/dev/null
  gexec layout apply --version 1 >/dev/null
  echo "layout: assigned node ${NODE_ID:0:8}... to zone gitlab (capacity 50G) and applied"
fi

# --- 2. buckets ----------------------------------------------------------------
for b in "${BUCKETS[@]}"; do
  if gexec bucket info "$b" >/dev/null 2>&1; then
    : # exists
  else
    gexec bucket create "$b" >/dev/null
    echo "bucket created: $b"
  fi
done
echo "buckets: ${#BUCKETS[@]} present"

# --- 3. API key ------------------------------------------------------------------
KEY_INFO="$(gexec key info --show-secret gitlab-app-key 2>/dev/null || true)"
if [[ -z "$KEY_INFO" ]]; then
  KEY_INFO="$(gexec key create gitlab-app-key)"
  echo "key gitlab-app-key: created"
else
  echo "key gitlab-app-key: exists"
fi
ACCESS_KEY="$(echo "$KEY_INFO" | grep -oE 'Key ID:[[:space:]]+[A-Za-z0-9]+' | awk '{print $NF}')"
SECRET_KEY="$(echo "$KEY_INFO" | grep -oE 'Secret key:[[:space:]]+[A-Za-z0-9+/=]+' | awk '{print $NF}')"
if [[ -z "$ACCESS_KEY" || -z "$SECRET_KEY" ]]; then
  echo "ERROR: could not parse garage key credentials" >&2
  exit 1
fi

for b in "${BUCKETS[@]}"; do
  gexec bucket allow --read --write --key gitlab-app-key "$b" >/dev/null 2>&1 || true
done
echo "key gitlab-app-key: granted read/write on all buckets"

# --- 4. Secrets (always reconciled to current key) ------------------------------
mksecret() { # name key file
  oc -n "$NS" create secret generic "$1" --from-file="$2=$3" \
    --dry-run=client -o yaml | oc apply -f - >/dev/null
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# rails consolidated object storage (fog/aws format)
cat > "$TMP/rails.yaml" <<EOF
provider: AWS
region: garage
aws_access_key_id: ${ACCESS_KEY}
aws_secret_access_key: ${SECRET_KEY}
endpoint: http://${EP}
aws_signature_version: 4
path_style: true
EOF
mksecret gitlab-object-storage config "$TMP/rails.yaml"
echo "secret gitlab-object-storage: reconciled"

# toolbox backup/restore (s3cmd format)
cat > "$TMP/s3cfg.ini" <<EOF
[default]
access_key = ${ACCESS_KEY}
secret_key = ${SECRET_KEY}
host_base = ${EP}
host_bucket = ${EP}
use_https = False
EOF
mksecret gitlab-object-storage-s3cmd config "$TMP/s3cfg.ini"
echo "secret gitlab-object-storage-s3cmd: reconciled"

# container registry (distribution s3 driver)
cat > "$TMP/registry.yaml" <<EOF
s3:
  accesskey: ${ACCESS_KEY}
  secretkey: ${SECRET_KEY}
  bucket: registry
  region: garage
  regionendpoint: http://${EP}
  secure: false
  v4auth: true
  pathstyle: true
EOF
mksecret gitlab-registry-storage config "$TMP/registry.yaml"
echo "secret gitlab-registry-storage: reconciled"

echo "done. GitLab CR can now consume the object-storage secrets."
