#!/usr/bin/env bash
# =============================================================================
# scripts/preflight.sh — Phase 0 discovery checks, re-runnable, read-only.
# Validates that the cluster matches what config/env.yaml expects.
# Exit 0 = all checks pass. No cluster mutations.
# Usage: scripts/preflight.sh [path/to/env.yaml]
# =============================================================================
set -euo pipefail

ENV_FILE="${1:-config/env.yaml}"

fail=0
pass() { printf 'PASS  %s\n' "$1"; }
warn() { printf 'WARN  %s\n' "$1"; }
bad()  { printf 'FAIL  %s\n' "$1"; fail=1; }
need() { command -v "$1" >/dev/null 2>&1 || { bad "required tool '$1' not found in PATH"; exit 2; }; }

need oc
command -v python3 >/dev/null 2>&1 || { bad "required tool 'python3' not found in PATH"; exit 2; }
python3 -c 'import yaml' 2>/dev/null || { bad "python3 'yaml' module (PyYAML) missing"; exit 2; }

# --- Load env config ----------------------------------------------------------
if [[ ! -f "$ENV_FILE" ]]; then bad "env file not found: $ENV_FILE"; exit 2; fi
get() { python3 -c '
import sys, yaml
with open(sys.argv[1]) as f:
    val = yaml.safe_load(f)
for part in sys.argv[2].strip(".").split("."):
    val = val[part]
if isinstance(val, bool):
    print("true" if val else "false")
elif isinstance(val, list):
    print(" ".join(str(x) for x in val))
else:
    print(val if val is not None else "")
' "$ENV_FILE" "$1"; }

CONNECTIVITY="$(get '.connectivity')"
DEFAULT_SC="$(get '.storage.defaultClass')"
APPS_NS="$(get '.rhoai.applicationsNamespace')"
GITLAB_NS="$(get '.namespaces.gitlab')"
RUNNER_NS="$(get '.namespaces.gitlabRunner')"
GL_PKG="$(get '.gitlab.operator.package')"
GL_SRC="$(get '.gitlab.operator.catalogSource')"
RUNNER_PKG="$(get '.runner.operator.package')"

printf '== preflight: connectivity=%s, env file=%s ==\n\n' "$CONNECTIVITY" "$ENV_FILE"

# --- 1. Cluster access & version ----------------------------------------------
if CLUSTER_VERSION="$(oc get clusterversion version -o jsonpath='{.status.desired.version}' 2>/dev/null)"; then
  pass "cluster reachable, version ${CLUSTER_VERSION}"
else
  bad "cannot reach cluster (oc get clusterversion failed)"
fi

WHOAMI="$(oc whoami 2>/dev/null || true)"
if [[ -n "$WHOAMI" ]]; then pass "authenticated as: ${WHOAMI}"; else bad "not authenticated (oc whoami)"; fi

# --- 2. Storage ---------------------------------------------------------------
if oc get storageclass "$DEFAULT_SC" >/dev/null 2>&1; then
  pass "default StorageClass '${DEFAULT_SC}' exists"
else
  bad "StorageClass '${DEFAULT_SC}' (from env.yaml) not found"
fi
RWX_CLASSES="$(oc get sc -o json | jq -r '[.items[] | select((.provisioner | startswith("file")) or (.provisioner | test("cephfs|nfs|efs|trident|isilon"))) | .metadata.name] | join(",")')"
if [[ -n "$RWX_CLASSES" ]]; then
  pass "RWX-capable StorageClasses: ${RWX_CLASSES}"
else
  warn "no RWX-capable StorageClass found — GitLab persistent data must be single-replica RWO (see BLOCKERS.md)"
fi

# --- 3. Catalog sources & GitLab operators ------------------------------------
for src in "$GL_SRC" redhat-operators; do
  STATE="$(oc get catalogsource "$src" -n openshift-marketplace -o jsonpath='{.status.connectionState.lastObservedState}' 2>/dev/null || true)"
  if [[ "$STATE" == "READY" ]]; then pass "CatalogSource ${src}: READY"; else bad "CatalogSource ${src}: state=${STATE:-missing}"; fi
done

for pkg in "$GL_PKG" "$RUNNER_PKG"; do
  if oc get packagemanifest "$pkg" >/dev/null 2>&1; then
    VER="$(oc get packagemanifest "$pkg" -o jsonpath='{.status.channels[0].currentCSVDesc.version}' 2>/dev/null || echo '?')"
    pass "packagemanifest '${pkg}' present (version ${VER})"
  else
    bad "packagemanifest '${pkg}' not found in any catalog"
  fi
done

# --- 4. RHOAI -----------------------------------------------------------------
if oc get datasciencecluster -o name 2>/dev/null | grep -q .; then
  DSC_NAME="$(oc get datasciencecluster -o name | head -1 | cut -d/ -f2)"
  DSC_READY="$(oc get datasciencecluster "$DSC_NAME" -o jsonpath='{.status.phase}' 2>/dev/null || true)"
  if [[ "$DSC_READY" == "Ready" ]]; then pass "DataScienceCluster/${DSC_NAME}: Ready"; else bad "DataScienceCluster/${DSC_NAME}: phase=${DSC_READY:-unknown}"; fi
else
  bad "no DataScienceCluster found — is RHOAI installed?"
fi

if oc get namespace "$APPS_NS" >/dev/null 2>&1; then
  pass "RHOAI applications namespace '${APPS_NS}' exists"
  NB_STREAMS="$(oc get imagestream -n "$APPS_NS" -o json | jq -r '[.items[] | select(.metadata.labels["opendatahub.io/notebook-image"]=="true") | .metadata.name] | length')"
  if [[ "$NB_STREAMS" -gt 0 ]]; then
    pass "${NB_STREAMS} workbench ImageStreams in ${APPS_NS}"
  else
    bad "no notebook-image ImageStreams in ${APPS_NS}"
  fi
else
  bad "RHOAI applications namespace '${APPS_NS}' missing"
fi

# --- 5. GPU (optional, informs CUDA variant) ----------------------------------
GPU_COUNT="$(oc get nodes -o json | jq '[.items[].status.capacity["nvidia.com/gpu"] // empty | tonumber] | add // 0')"
if [[ "$GPU_COUNT" -gt 0 ]]; then
  pass "GPU nodes detected: ${GPU_COUNT} nvidia.com/gpu total"
else
  warn "no GPUs detected — CUDA workbench variant will be a template only"
fi

# --- 6. Proxy / mirrors per connectivity mode ---------------------------------
PROXY_SPEC="$(oc get proxy.config.openshift.io cluster -o jsonpath='{.spec.httpProxy}' 2>/dev/null || true)"
if [[ "$CONNECTIVITY" == "connected" ]]; then
  [[ -z "$PROXY_SPEC" ]] && pass "connected mode: no egress proxy configured (direct)"
  IDMS_COUNT="$(oc get imagedigestmirrorsets -o name 2>/dev/null | wc -l || echo 0)"
  ITMS_COUNT="$(oc get imagetagmirrorsets -o name 2>/dev/null | wc -l || echo 0)"
  if [[ "$IDMS_COUNT" -eq 0 && "$ITMS_COUNT" -eq 0 ]]; then
    pass "connected mode: no IDMS/ITMS mirror sets (expected)"
  else
    warn "connected mode but IDMS/ITMS present — verify they are intentional"
  fi
else
  # disconnected mode expectations
  MIRROR_HOST="$(get '.mirror.registryHost')"
  [[ -n "$MIRROR_HOST" ]] && pass "disconnected mode: mirror host configured (${MIRROR_HOST})" \
                           || bad "disconnected mode: .mirror.registryHost empty in env.yaml"
  [[ -n "$PROXY_SPEC" ]] && warn "proxy configured — ensure mirror traffic bypasses it correctly"
  IDMS_COUNT="$(oc get imagedigestmirrorsets -o name 2>/dev/null | wc -l || echo 0)"
  [[ "$IDMS_COUNT" -gt 0 ]] && pass "disconnected mode: ${IDMS_COUNT} ImageDigestMirrorSet(s) present" \
                             || warn "disconnected mode: no IDMS present — has Phase 1 mirroring run?"
fi

# --- 7. Target namespaces not yet clobbered ------------------------------------
for ns in "$GITLAB_NS" "$RUNNER_NS"; do
  if oc get namespace "$ns" >/dev/null 2>&1; then
    warn "namespace '${ns}' already exists — re-run (idempotent) or review contents"
  else
    pass "namespace '${ns}' free"
  fi
done

printf '\n'
if [[ "$fail" -eq 0 ]]; then
  printf 'preflight: ALL CHECKS PASSED\n'
else
  printf 'preflight: FAILURES PRESENT — fix before proceeding\n'
  exit 1
fi
