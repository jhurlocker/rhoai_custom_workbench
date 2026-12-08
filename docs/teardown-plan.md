> Status: explicitly approved and executed on 2026-12-07. The list below is the retained dry-run record.

# Retired in-cluster build teardown — execution record

At this runner-only teardown step, GitLab was retained for a separate review.
The runner stack below has been deleted. GitLab was subsequently removed under
the separate approval recorded in gitlab-teardown-plan.md.

Approved runner deletion order:

1. `Runner/gitlab-runner` in `gitlab-runner` (allow its finalizer to reconcile
   while the Runner Operator is still present).
2. Namespaced RBAC granting `gitlab-ci-build` use:
   `RoleBinding/gitlab-ci-use-gitlab-ci-build-scc` and
   `Role/use-gitlab-ci-build-scc` in `gitlab-runner-jobs`.
3. `SecurityContextConstraints/gitlab-ci-build` (cluster-scoped; used only by
   this retired build path). Do not delete or modify built-in nested-container,
   restricted-v3, or pipelines-scc.
4. `Namespace/gitlab-runner-jobs`, including the two retained Buildah probe pods,
   gitlab-ci SA, runner-manager RBAC, NetworkPolicy/build-egress-only,
   EgressFirewall/default, and generated Secrets/ConfigMaps.
5. `Subscription/gitlab-runner-operator`, its installed
   `ClusterServiceVersion/gitlab-runner-operator.v1.54.1`, and
   `OperatorGroup/gitlab-runner` in `gitlab-runner`, then that namespace.
   Namespace contents include the controller/manager deployments, replica sets,
   runner-token Secret, ConfigMaps, service accounts, service, and operator RBAC.
   Copied CSVs for other operators are not cluster-wide uninstalls.
6. GitLab token/API work was canceled by the user. No token API was used;
   application data and stored tokens were removed in the later approved
   GitLab database/PVC teardown.

The previously proposed `gitlab-ci-use-nested-container-scc` RoleBinding was
never created; the live scan found none. Teardown will skip absent resources.

Live namespace inventories are recorded in
`progress/evidence/script-first/{runner,jobs}-namespace-inventory.txt` (local,
ignored by git). No PVC was present in either runner namespace at discovery.

Obsolete repository code removed as part of the pivot: deploy/gitlab-runner/,
runner registration/postinstall and policy/probe rendering scripts,
workbench-builder/.gitlab-ci.yml, ci/adr013.yml, images/hello/, and Buildah/runner
settings and image inventory entries. Their history remains in git.
