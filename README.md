# rhoai_custom_workbench

GitLab + GitLab Runner on OpenShift, building and registering custom Red Hat
OpenShift AI (RHOAI) workbench images — connected **and** disconnected, driven
by a single config switch.

## Status
Phase 0 (discovery & prerequisites) complete. See `config/env.yaml` for the
active environment profile.

## Layout
```
config/env.yaml          # the one switch: connectivity + environment facts
scripts/preflight.sh     # read-only cluster checks against env.yaml
deploy/                  # kustomize bases + connected/disconnected overlays (phases 2-3)
workbench-builder/       # GitLab CI project that builds workbench images (phase 5)
mirror/                  # oc-mirror config, disconnected only (phase 1)
```

## Quick start (connected mode)
```sh
scripts/preflight.sh     # verify cluster matches config/env.yaml
oc apply -k deploy/gitlab/overlays/connected       # phase 2
oc apply -k deploy/gitlab-runner/overlays/connected # phase 3
```

Docs land in `docs/` in phase 8.
