# Adding a workbench recipe

1. Create `workbench-builder/recipes/<name>/` with a Containerfile,
   `requirements.txt`, `image.yaml`, and a user-facing `README.md`.
2. Discover the shipped image for the installed RHOAI release from its existing
   ImageStreams. Pin the full `registry.redhat.io/...@sha256:...` reference; do
   not substitute an unrelated Jupyter/code-server base.
3. Pin Python requirements with exact `name==version` entries. The staging
   download accepts wheels only; build wheels on a compatible controlled host
   first if a dependency has no matching binary distribution.
4. Keep internal hostnames, cluster domains and credentials out of READMEs.
   Use placeholders. Real defaults belong in config/env.yaml or environment
   overrides, and secrets belong in runtime Secrets or host auth files.
5. Keep the shipped launch behavior, port 8888 and `/opt/app-root/src`. The
   prepare command inspects OCI Entrypoint/Cmd and generates the README wrapper
   and exact default Cmd. End the recipe Containerfile with `USER 1001` and
   `WORKDIR /opt/app-root/src`; make added files writable by group 0.
6. Run prepare, build, test, push and register. Also run the index-mode and
   network-disabled wheelhouse validation appropriate to the recipe.

Example metadata (replace the digest with the discovered full value):

```yaml
name: my-recipe
displayName: My workbench
description: What this image adds and which runtime settings it needs.
baseImage: registry.redhat.io/rhoai/shipped-workbench@sha256:<64-hex-digest>
rhoaiVersion: "3.5"
recommendedAccelerators: []
order: 30
service: jupyter
imports: [my_package]
software:
  - name: Python
    version: "3.12"
allowRpm: false
```

The bundled documentation is always the recipe's local README. No GitLab docs
transport, API token, deploy token or fetch-docs step is involved.

No RPMs are installed by the supplied recipes. A future recipe that invokes
`dnf`, `microdnf` or `yum` must explicitly set `allowRpm: true` and configure a
local `mirror.rpmRepoUrl`; it must disable other repositories itself. A
wheelhouse build with `--network=none` also needs any RPM artifacts staged
locally. Do not copy entitlement or unpinned-package steps from upstream samples.

The optional `kiro` metadata selects a versioned official glibc archive by the
base architecture. Its SHA-256 must be pinned for that architecture; prepare
checks both the digest and `kiro-cli --version`. Add an explicitly verified
`aarch64` checksum when supplying an ARM base/recipe; the shipped cluster recipe
is amd64. The build extracts the checked zip offline without installing unzip.
Do not test sign-in, bake credentials, or run curl-pipe-bash installers.

ImageStream generation sets both notebook-image and dashboard labels, display
annotations, recommended accelerators, and software/dependency tag annotations.
The `custom` tag references only a pushed immutable digest. Registration requires
a matching image-ID push receipt; no source tag is registered.

Upstream design references:

- [Custom workbench template and metadata](https://github.com/opendatahub-io/notebooks/tree/main/custom-workbenches/src)
- [Workbench example requirements](https://github.com/opendatahub-io/notebooks/tree/main/examples)
- [RHOAI 3.5 custom workbenches](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/managing_openshift_ai/creating-custom-workbench-images)

The requested `examples/jupyterlab-with-elyra/README.md` path no longer exists
on upstream main; runtime requirements are checked against the shipped bases
and current RHOAI documentation instead. Collection `validate.py` files under
custom-workbenches/src provide per-package validation examples, not dependency
pins copied into these recipes.
