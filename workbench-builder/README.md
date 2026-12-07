# workbench-builder

GitLab project that builds custom RHOAI workbench images.

- `images/<name>/` — one folder per image: `Containerfile`, pinned
  `requirements.txt`, `image.yaml` (display metadata), `tests/`
- `.gitlab-ci.yml` — the pipeline (lint → build → test → scan → push →
  register → notify); currently the Phase 4 toolchain validation
  (Buildah build/push/pull; ADR-013 posture remains provisional)
- `ci/` — reusable CI templates and scripts (populated in Phase 5)

The platform repo (`rhoai_custom_workbench`) mirrors this project's content;
the GitLab project at
`https://gitlab.apps.ocp.52l7g.sandbox5432.opentlc.com/platform/workbench-builder`
is where pipelines run.

`ci/adr013.yml` contains opt-in protected-ref audit jobs, selected with
`ADR013_PROBE=posture|image|service`. The image job must fail before pod creation;
the service test sets the pod-spec feature flag false in job variables to prove
it cannot override administrator policy. Inspect admitted pod specs, not just
job success. A local audit template is not evidence of a completed live test.

Build jobs have no Kubernetes API token. Package egress is closed until an
internal mirror is approved; vendor dependencies into the build context in the
meantime. New FROM images must be staged into the approved registry first.
