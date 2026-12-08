# Workbench base inventory

`imageset-config.yaml` is an oc-mirror v2 inventory containing only the two
shipped, digest-pinned RHOAI workbench bases used by the host build recipes.
Buildah, GitLab, and Runner images have been removed from the solution.

Use the generated mirror mappings as the explicit full references in
`mirror.baseImages` in the disconnected environment config. The host script
requires the original digest to remain unchanged. No cluster-wide mirror
configuration is applied automatically.

See [the air-gap runbook](../docs/air-gap.md) for image and bundle transfer.
