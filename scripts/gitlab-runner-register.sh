#!/usr/bin/env bash
# =============================================================================
# scripts/gitlab-runner-register.sh — create a group runner in GitLab via the
# current runner-creation workflow (API POST /user/runners -> glrt- token) and
# store the token in Secret gitlab-runner-token (key: runner-token) in the
# gitlab-runner namespace. Idempotent: keeps an existing secret unless --force.
# No deprecated registration tokens are used.
# Usage: scripts/gitlab-runner-register.sh [--force]
# Requires: Secret gitlab-root-pat (gitlab-system) with a root PAT (api scope).
# =============================================================================
set -euo pipefail

NS_RUNNER="gitlab-runner"
SECRET_NAME="gitlab-runner-token"
GROUP="platform"

GITLAB_URL="$(python3 -c '
import yaml
with open("config/env.yaml") as f:
    print(yaml.safe_load(f)["cluster"]["ingressDomain"])')"
GITLAB_URL="https://gitlab.${GITLAB_URL}"

PAT="$(oc -n gitlab-system get secret gitlab-root-pat -o jsonpath='{.data.token}' | base64 -d)"
AUTH=(-H "PRIVATE-TOKEN: $PAT")

if [[ "${1:-}" == "--force" ]] && oc -n "$NS_RUNNER" get secret "$SECRET_NAME" >/dev/null 2>&1; then
  echo "--force: deleting existing secret (runner keeps working until you re-create it in GitLab)"
  oc -n "$NS_RUNNER" delete secret "$SECRET_NAME" >/dev/null
fi

if oc -n "$NS_RUNNER" get secret "$SECRET_NAME" >/dev/null 2>&1; then
  echo "secret ${SECRET_NAME}: exists (keeping; use --force to rotate)"
  exit 0
fi

echo "looking up group '${GROUP}' at ${GITLAB_URL} ..."
GROUP_ID="$(curl -s "${AUTH[@]}" "${GITLAB_URL}/api/v4/groups/${GROUP}" | jq -r '.id // empty')"
if [[ -z "$GROUP_ID" ]]; then
  echo "ERROR: group '${GROUP}' not found via API" >&2
  exit 1
fi
echo "group id: ${GROUP_ID}"

echo "creating group runner (glrt- workflow) ..."
RESP="$(curl -s -X POST "${AUTH[@]}" "${GITLAB_URL}/api/v4/user/runners" \
  --data-urlencode "runner_type=group_type" \
  --data-urlencode "group_id=${GROUP_ID}" \
  --data-urlencode "description=OpenShift platform runner (kubernetes executor)" \
  --data-urlencode "tag_list=openshift,image-build" \
  --data-urlencode "maintenance_note=managed by deploy/gitlab-runner in rhoai_custom_workbench" \
  --data-urlencode "locked=true" \
  --data-urlencode "run_untagged=false")"

TOKEN="$(echo "$RESP" | jq -r '.token // empty')"
if [[ -z "$TOKEN" ]]; then
  echo "ERROR: API did not return a token:" >&2
  echo "$RESP" | jq . >&2
  exit 1
fi

oc -n "$NS_RUNNER" create secret generic "$SECRET_NAME" --from-literal="runner-token=${TOKEN}" >/dev/null
RUNNER_ID="$(echo "$RESP" | jq -r '.id')"
echo "runner #${RUNNER_ID} created; token stored in Secret ${NS_RUNNER}/${SECRET_NAME}"
echo "done."
