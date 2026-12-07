#!/usr/bin/env bash
# Project-only runner reconciliation. Uses the current glrt- token workflow.
# Administrative PAT use must be authorized; credentials stay in Secrets.
set -euo pipefail
if [[ $# -ne 0 ]]; then
  echo 'Usage: scripts/gitlab-runner-register.sh (reconciles policy; no destructive --force)' >&2
  exit 2
fi
exec python3 scripts/gitlab-runner-register.py
