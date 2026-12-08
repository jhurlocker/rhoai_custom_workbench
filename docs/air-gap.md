# Preparing and transferring an offline build

Use a staging host with the target architecture, Podman access to the pinned
RHOAI bases, and access to the approved Python/Kiro download sources.

```sh
workbench-builder/build-workbench.sh prepare datascience-maas
workbench-builder/build-workbench.sh prepare codeserver-kiro
```

Prepare downloads Python wheels **inside each exact base image**. The Kiro
recipe also downloads its versioned official Linux glibc zip, checks its pinned
SHA-256 and version, and bundles it for offline extraction. Each tarball includes
the recipe and local README, wheelhouse, inspected launch metadata, generated
startup wrapper/Containerfile, and a manifest of all file checksums. No authfile,
MaaS key, registry credential, or CA private material is bundled.

Mirror the two base digests using `mirror/imageset-config.yaml` with oc-mirror
v2 on the connected side:

```sh
oc mirror --config mirror/imageset-config.yaml file:///path/to/base-images --v2
# Transfer the resulting archive directory to the disconnected side, then:
oc mirror --config mirror/imageset-config.yaml --from file:///path/to/base-images \
  docker://mirror.example.com --v2
```

Review the generated mapping files to learn the exact destination pull specs.
Host builds use explicit mirrored names and do not require applying cluster-wide
IDMS/ITMS/CatalogSources. Set `connectivity: disconnected`, `mirror.registryHost`,
and each full `mirror.baseImages.<recipe>` mapping in the air-gap env.yaml.
Each mirrored digest must match its recipe's original digest. Pull the bases
from the internal mirror before building, using the host's trusted CA/auth.

Transfer this repository, the two recipe tarballs and their `.sha256` files.
Check the outer checksums before extracting, using a trusted copy of each
checksum file:

```sh
cd /path/to/transferred/bundles
sha256sum -c datascience-maas.tar.gz.sha256
sha256sum -c codeserver-kiro.tar.gz.sha256
mkdir -p /path/to/repo/workbench-builder/.work/datascience-maas/context
mkdir -p /path/to/repo/workbench-builder/.work/codeserver-kiro/context
tar -xzf datascience-maas.tar.gz -C /path/to/repo/workbench-builder/.work/datascience-maas/context
tar -xzf codeserver-kiro.tar.gz -C /path/to/repo/workbench-builder/.work/codeserver-kiro/context
```

Configure the local output registry and RHOAI namespace, then build/test/push and
register using only the internal mirror, registry and cluster API:

```sh
PACKAGE_MODE=wheelhouse workbench-builder/build-workbench.sh build datascience-maas
PACKAGE_MODE=wheelhouse workbench-builder/build-workbench.sh test datascience-maas
PACKAGE_MODE=wheelhouse workbench-builder/build-workbench.sh push datascience-maas
PACKAGE_MODE=wheelhouse workbench-builder/build-workbench.sh register datascience-maas
```

Repeat for code-server. `all` in disconnected mode skips connected prepare and
uses the transferred context. Every file is verified against the manifest before
build. Wheelhouse builds enforce `--pull=never --network=none` and pip
`--no-index --find-links`; the required base must already be cached from the
internal mirror. The import/CLI runtime checks also run with network disabled.
The HTTP startup test uses a private container network and loopback-only host
port mapping.

A configured internal PyPI mirror can instead use `PACKAGE_MODE=index` and
`INDEX_URL`, but that build intentionally needs access to the mirror. It is not
the network-disabled wheelhouse validation.

**Kiro's runtime remains connected.** Its hosted AWS service and sign-in do not
work in a fully air-gapped workbench. The offline check only runs
`kiro-cli --version`; it never attempts login. MaaS similarly needs access to the
configured internal MaaS endpoints at runtime.

Current validation demonstrates disabled networking during builds on a connected
host; a complete disconnected cluster/mirror installation must be validated in
the target environment separately.
