# ADR-013 review probes

ADR-013 remains provisional. Run only against the dedicated `gitlab-runner-jobs`
namespace. Probe evidence belongs in `progress/evidence/adr-013/` (ignored by git).
Never enable Buildah debug logging with CI credentials in its environment: the
re-exec debug line includes environment variables. Use `env -i` for CI probes.

1. Apply `root-runtime-default.yaml`. Inspect `openshift.io/scc`, securityContext,
   `id`, `/proc/self/uid_map`, and `buildah --log-level=debug bud` output.
2. `userns-rbac.yaml` grants only `use` of the existing `nested-container` SCC to
   `gitlab-ci` in the build namespace. It does not create/modify an SCC. It is
   pending explicit approval following an automatic approval review rejection.
3. Configure the runner's administrator-owned `pod_spec` JSON patch with
   `hostUsers: false`, required SCC `nested-container`, UID/GID/fsGroup 0, SELinux
   `container_engine_t`; remove SETFCAP because nested-container does not allow
   explicitly adding it. Test RuntimeDefault first, then Unconfined if required.
4. Use a protected-ref pipeline to capture pod admission and UID maps while it
   runs; confirm build/push/pull, then run negative image/service/project tests.

`allowed_services = []` alone does not deny services in Runner 19.6.2. The
administrator-owned pod_spec JSON patch removes all containers after build and
helper; sidecars requested by jobs cannot execute. Validate the rendered pod and
negative service job, not only the configuration text.

The manager is currently held at zero replicas using `hold-runner.json`.
After the approved project-only registration has been verified, remove the hold:

```sh
oc patch runner gitlab-runner -n gitlab-runner --type=merge -p '{"spec":{"deploymentSpec":null}}'
```

No new project/pipeline or nested-container RBAC has been applied while approval
is pending. The userns ConfigMaps pass server dry-run only; no successful build
is implied. Run RuntimeDefault first, and inspect the live pod's hostUsers map.
