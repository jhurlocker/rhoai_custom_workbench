#!/usr/bin/env bash
# =============================================================================
# scripts/gitlab-runner-postinstall.sh — link the namespace's auto-generated
# internal-registry dockercfg secret to the gitlab-ci ServiceAccount so CI job
# pods can pull from image-registry.openshift-image-registry.svc:5000.
# The secret name is generated per-namespace, hence a script rather than a
# static manifest. Idempotent.
# Usage: scripts/gitlab-runner-postinstall.sh [jobs-namespace]
# =============================================================================
set -euo pipefail

NS="${1:-gitlab-runner-jobs}"
SA="gitlab-ci"

SECRET="$(oc -n "$NS" get sa "$SA" -o json | jq -r '[.secrets[]? | select(.name | test("dockercfg"))][0].name // empty')"
if [[ -z "$SECRET" ]]; then
  echo "no dockercfg secret found on SA ${SA} in ${NS} (wait a few seconds after namespace creation)" >&2
  exit 1
fi

if oc -n "$NS" get sa "$SA" -o json | jq -e --arg s "$SECRET" '[.imagePullSecrets[]?.name] | index($s)' >/dev/null; then
  echo "SA ${SA}: imagePullSecret ${SECRET} already linked"
else
  oc -n "$NS" secrets link "$SA" "$SECRET" --for=pull >/dev/null
  echo "SA ${SA}: linked imagePullSecret ${SECRET}"
fi
echo "done."
