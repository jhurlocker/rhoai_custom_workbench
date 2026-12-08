# Workbench builder

`build-workbench.sh` is a Bash host-Podman driver. It uses a small Python/PyYAML
helper for configuration, OCI metadata, checksums, zip extraction, and
ImageStream YAML. It never reads Kubernetes registry Secrets automatically.

```sh
./build-workbench.sh [--config ../config/env.yaml] [--env-file build.env] COMMAND RECIPE
```

| Command | Behavior |
|---|---|
| `prepare` | Connected staging: pull/cache the pinned base using host auth; download pinned wheels inside it; include local recipe/README and Kiro archive; inspect original launch; generate wrapper, manifest, checksum tarball |
| `build` | Verify every bundle file; use the mirrored base in disconnected mode; install offline with network disabled, or use an explicitly configured internal package index |
| `test` | Random UID/group 0 imports and Kiro version with network disabled; empty home volume; real workbench HTTP on 8888 under NB_PREFIX; README seed and preservation on restart |
| `push` | Require a passing test for the exact image ID; push to configured registry with an immutable bundle/config-ID-derived tag; audit configuration/history and added layers for sensitive data; record registry digest |
| `register` | Require a matching push receipt; apply ImageStream metadata and digest reference in the configured RHOAI namespace |
| `all` | Connected: prepare then build/test/push/register. Disconnected: use an already transferred verified context, then build/test/push/register |

## Settings

`config/env.yaml` is the default. Environment variables override individual
settings. An optional env file accepts only these data assignments (no shell
execution):

```sh
CONNECTIVITY=connected
PACKAGE_MODE=wheelhouse
TARGET_REGISTRY=quay.io/your-namespace
# Optional private registry auth, never committed:
REGISTRY_AUTH_FILE=/secure/path/auth.json
# Optional build default, never a MaaS API key:
MAAS_API_URL_DEFAULT=https://maas.example.com
# Optional internal index mode:
# PACKAGE_MODE=index
# INDEX_URL=https://packages.example.com/simple
# CA_BUNDLE=/secure/path/organization-ca.pem
```

`PREPARE_INDEX_URL` controls the connected staging source. `INDEX_URL` is only
for an explicitly configured internal index during an index-mode build; public
PyPI hostnames are rejected there. `CA_BUNDLE` is mounted as an ephemeral build
secret and used for Python/pip HTTPS; configure host registry trust separately.
Never embed credentials in URLs. Source/destination registry logins use Podman's
host auth or `REGISTRY_AUTH_FILE`.

Generated state lives at `.work/<recipe>/`; bundles at `dist/<recipe>.tar.gz`
and `.sha256`. `WORKBENCH_WORK_DIR`/`WORKBENCH_DIST_DIR` override those roots.
Commands for one recipe are serialized with flock. Re-running `prepare` includes
current local README/recipe changes; checksum verification rejects modified or
unlisted bundle files before building.

The shipped bases launch differently: datascience has Entrypoint
`["start-notebook.sh"]` and no Cmd; code-server has no Entrypoint and Cmd
`["/opt/app-root/bin/run-code-server.sh"]`. The generated wrapper preserves these
arguments. It maps NB_PREFIX to NOTEBOOK_BASE_URL only when the latter is unset **and**
NOTEBOOK_ARGS does not already contain --ServerApp.base_url. RHOAI injects that
CLI flag itself; adding the environment fallback in that case makes Jupyter
reject a duplicate setting. The Jupyter integration test includes the real
controller-style NOTEBOOK_ARGS and verifies its status API under the prefix.

## Validation

```sh
python3 -m unittest discover -s workbench-builder/tests -v
```

For a connected index-mode integration test without deploying a package mirror,
serve prepared wheels on loopback in a separate terminal:

```sh
python3 workbench-builder/tests/local-index.py \
  --wheelhouse workbench-builder/.work/datascience-maas/context/wheelhouse
PACKAGE_MODE=index INDEX_URL=http://127.0.0.1:17860/simple BUILD_NETWORK=host \
  workbench-builder/build-workbench.sh build datascience-maas
PACKAGE_MODE=index workbench-builder/build-workbench.sh test datascience-maas
```

That temporary loopback mirror is a validation fixture, not a production package
service. Stop it afterward. `BUILD_NETWORK=host` is needed only for this local
fixture; use the default isolated network with a normal internal mirror.

Before each push, the image audit scans configuration, build history and every
added image layer, checks common credential-file paths, and compares against the
host's Quay credential bytes in memory without printing them. It also rejects
the configured internal cluster domain in added content. Audit reports contain
only counts and redacted locations/reasons, and stay in ignored build state.
This supplements the controlled recipe inputs; it is not a claim of a complete
security review of Red Hat's shipped base or the official Kiro binary.
