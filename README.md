# Custom RHOAI workbench images

Build custom workbench images with **Podman on a build host**, then push them to
a registry and register their immutable digests in OpenShift AI. No in-cluster
builds or Kubernetes GitLab Runner are required. A future shell executor can
invoke the same script.

Two recipes are included:

| Recipe | Shipped RHOAI 3.5 base | Addition |
|---|---|---|
| `datascience-maas` | CPU datascience Jupyter | Pinned Python utilities and MaaS usage guide |
| `codeserver-kiro` | CPU code-server | Official Kiro CLI and device-flow guide |

Recipe READMEs stay alongside the build script in this repository. They install
outside the workbench home/PVC and seed `$HOME/README.md` only when it is absent.
Kiro can be bundled and built offline, but its hosted service needs runtime
HTTPS access to AWS and user sign-in.

## Quick start

Install Podman, Python 3 with PyYAML, curl, tar, flock, and the OpenShift CLI.
Copy `config/env.example.yaml` to the local, gitignored `config/env.yaml`, set
the target registry and cluster settings, then log in
to the source and destination registries on the host:

```sh
cp -n config/env.example.yaml config/env.yaml
# Edit config/env.yaml for your environment.
podman login registry.redhat.io
podman login quay.io
oc login https://api.example.com:6443
scripts/preflight.sh

workbench-builder/build-workbench.sh prepare datascience-maas
workbench-builder/build-workbench.sh build datascience-maas
workbench-builder/build-workbench.sh test datascience-maas
workbench-builder/build-workbench.sh push datascience-maas
workbench-builder/build-workbench.sh register datascience-maas
```

The default wheelhouse build uses `podman build --network=none` and
`pip install --no-index --find-links`. `prepare` downloads wheels **inside the
pinned base image**, matching its Python, glibc, and architecture. Repeat with
`codeserver-kiro`, or use `all` to run the sequence.

Use a host authfile or environment variables for credentials; never put them in
recipes or git. Private destination registries also need namespace-scoped pull
credentials in OpenShift.

- [Build-host usage](workbench-builder/README.md)
- [Adding a recipe](docs/adding-a-recipe.md)
- [Air-gap preparation and transfer](docs/air-gap.md)
- [Validation record](docs/validation.md)
- [Retired GitLab teardown plan](docs/gitlab-teardown-plan.md)

Generated `.work/` contexts, wheels, test/push receipts, and `dist/` bundles are
ignored by git. There is no automatic runner registration or in-cluster build
configuration in this solution.

## Onboarding users with GitOps

The [GitOps onboarding templates](gitops/README.md) create each user's OpenShift
AI project and workbench, with `MAAS_API_URL` preset from a ConfigMap. Users
create their own MaaS key in the dashboard and add `MAAS_API_KEY` as a Secret
environment variable; Argo preserves these dashboard edits.
