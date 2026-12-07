#!/usr/bin/env bash
# =============================================================================
# scripts/approve-installplans.sh — approve pending OLM InstallPlans in a
# namespace (for Subscriptions with manual approval, e.g. the GitLab Operator
# per GitLab's OpenShift recommendation). Read-only until it approves.
# Usage: scripts/approve-installplans.sh <namespace> [--all]
#   --all approves every pending plan; default approves only the most recent.
# =============================================================================
set -euo pipefail

NS="${1:?usage: approve-installplans.sh <namespace> [--all]}"
MODE="${2:-}"

PENDING="$(oc -n "$NS" get installplan -o json | jq -r '[.items[] | select(.spec.approved != true) | (.metadata.name + " " + .metadata.creationTimestamp)] | sort_by(split(" ")[1]) | .[] | split(" ")[0]')"
if [[ -z "$PENDING" ]]; then
  echo "no pending InstallPlans in $NS"
  exit 0
fi

if [[ "$MODE" == "--all" ]]; then
  PLANS="$PENDING"
else
  PLANS="$(echo "$PENDING" | tail -1)"
fi

for plan in $PLANS; do
  echo "approving InstallPlan $plan in $NS"
  oc -n "$NS" patch installplan "$plan" --type=merge -p '{"spec":{"approved":true}}' >/dev/null
done
echo "done. CSVs will install shortly."
