#!/usr/bin/env bash
# Read-only checks for script-first host builds and RHOAI registration.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="${1:-$ROOT/config/env.yaml}"
for tool in podman python3 oc curl tar sha256sum flock; do
  command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; exit 1; }
done
python3 -c 'import yaml'
podman info --format 'Podman: {{.Host.Arch}}, rootless={{.Host.Security.Rootless}}'
oc whoami
NS="$(python3 - "$CONFIG" <<'PY'
import sys,yaml
print(yaml.safe_load(open(sys.argv[1]))['rhoai']['applicationsNamespace'])
PY
)"
oc get namespace "$NS" -o name
oc get datasciencecluster -o custom-columns=NAME:.metadata.name,PHASE:.status.phase
for recipe in "$ROOT"/workbench-builder/recipes/*/image.yaml; do
  python3 "$ROOT/workbench-builder/lib/workbench.py" settings --config "$CONFIG" --recipe "$recipe" >/dev/null
  echo "Recipe configuration valid: $(basename "$(dirname "$recipe")")"
done
echo 'Preflight passed. Registry login and recipe build/test are validated by the build script.'
