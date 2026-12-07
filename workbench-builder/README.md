# workbench-builder

GitLab project that builds custom RHOAI workbench images.

- `images/<name>/` — one folder per image: `Containerfile`, pinned
  `requirements.txt`, `image.yaml` (display metadata), `tests/`
- `.gitlab-ci.yml` — the pipeline (lint → build → test → scan → push →
  register → notify); currently the Phase 4 toolchain validation
  (rootless Buildah build/push/pull)
- `ci/` — reusable CI templates and scripts (populated in Phase 5)

The platform repo (`rhoai_custom_workbench`) mirrors this project's content;
the GitLab project at
`https://gitlab.apps.ocp.52l7g.sandbox5432.opentlc.com/platform/workbench-builder`
is where pipelines run.
