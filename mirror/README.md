# Phase 1 image inventory

`imageset-config.yaml` uses oc-mirror v2 and includes the exact Buildah digest
used in the runner allowlist and CI, plus the three discovered RHOAI bases.
This is a seed inventory. Connected mode previously skipped Phase 1: GitLab
component images, certified operator catalogs, matching runner/helper images,
and future lint/test/scan images must be inventoried before a disconnected run.
No mirroring or generated cluster mirror configuration has been applied.

```sh
oc mirror --config mirror/imageset-config.yaml file:///path/to/images --v2
# Transfer the archive to the disconnected mirror host, then:
oc mirror --config mirror/imageset-config.yaml --from file:///path/to/images docker://MIRROR --v2
```

Validate generated mappings and pull every image on the disconnected cluster.
Applying cluster-wide IDMS/ITMS/CatalogSources requires the cluster owner's
approval. A build image digest bump must update config/env.yaml, this inventory,
CI, and the exact runner allowlist together.
