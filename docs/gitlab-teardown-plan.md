> Status: explicitly approved and executed on 2026-12-07. The list below is the retained dry-run record.

# GitLab removal — approved execution record

The runner namespace stack and custom build SCC have already been deleted under
explicit user approval. GitLab deletion has completed after the separate approval. No GitLab PAT or docs token
has been read/used for this pivot.

This proposed plan permanently erases GitLab repositories, PostgreSQL data,
Garage object/registry data, user/project/group tokens stored in GitLab, and its
credentials. The five PVCs total **126Gi** and the StorageClass reclaim policy
is **Delete**, so the backing EBS volumes are expected to be deleted.

| PVC | Requested storage |
|---|---|
| garage-data | 50Gi |
| garage-meta | 1Gi |
| gitlab-postgres-data | 20Gi |
| gitlab-redis-data | 5Gi |
| repo-data-gitlab-gitaly-0 | 50Gi |

Deletion order (OLM-managed items already removed by uninstall are skipped):

1. `gitlab.apps.gitlab.com/gitlab` in `gitlab-system`.
2. `subscription.operators.coreos.com/gitlab-operator-kubernetes` in `gitlab-system`.
3. `clusterserviceversion.operators.coreos.com/gitlab-operator-kubernetes.v3.6.3` in `gitlab-system`.
4. `operatorgroup.operators.coreos.com/gitlab-system` in `gitlab-system`.
5. `namespace/gitlab-system` (cluster-scoped).
6. `ClusterRole/gitlab-metrics-reader` (cluster-scoped).
7. `ClusterRole/gitlab-operator-kubernet-7Dp6uKnFULJz9Frz2mK7TUmtWunD1hqqdh3Z2M` (cluster-scoped).
8. `ClusterRole/gitlab-operator-kubernet-7JTpeiDXmF5t0WEpsAE7YzWQSJZ7T2ZnsCYaTN` (cluster-scoped).
9. `ClusterRole/gitlab-operator-kubernet-8J8UPcVu7WgDyID3aoil6OaEAusIfGPGLXQDCf` (cluster-scoped).
10. `ClusterRole/gitlab-prometheus-server` (cluster-scoped).
11. `ClusterRole/gitlab-runner-metrics-reader` (cluster-scoped).
12. `ClusterRole/gitlabs.apps.gitlab.com-v1beta1-admin` (cluster-scoped).
13. `ClusterRole/gitlabs.apps.gitlab.com-v1beta1-crdview` (cluster-scoped).
14. `ClusterRole/gitlabs.apps.gitlab.com-v1beta1-edit` (cluster-scoped).
15. `ClusterRole/gitlabs.apps.gitlab.com-v1beta1-view` (cluster-scoped).
16. `ClusterRole/olm.og.gitlab-system.admin-4BGOgncMXj2pBdxavz0RiSzwNe5liQWjU8kHDW` (cluster-scoped).
17. `ClusterRole/olm.og.gitlab-system.edit-2I3hPZdx5Mngy17suLULOx4NzZj37duZ83FieI` (cluster-scoped).
18. `ClusterRole/olm.og.gitlab-system.view-3zhdphZ3PjtVqDw0RDzLWGdt6L103U2znlC8L5` (cluster-scoped).
19. `ClusterRole/runners.apps.gitlab.com-v1beta2-admin` (cluster-scoped).
20. `ClusterRole/runners.apps.gitlab.com-v1beta2-crdview` (cluster-scoped).
21. `ClusterRole/runners.apps.gitlab.com-v1beta2-edit` (cluster-scoped).
22. `ClusterRole/runners.apps.gitlab.com-v1beta2-view` (cluster-scoped).
23. `ClusterRoleBinding/gitlab-controller-manager-service-system:auth-delegator` (cluster-scoped).
24. `ClusterRoleBinding/gitlab-operator-kubernet-7Dp6uKnFULJz9Frz2mK7TUmtWunD1hqqdh3Z2M` (cluster-scoped).
25. `ClusterRoleBinding/gitlab-operator-kubernet-7JTpeiDXmF5t0WEpsAE7YzWQSJZ7T2ZnsCYaTN` (cluster-scoped).
26. `ClusterRoleBinding/gitlab-operator-kubernet-8J8UPcVu7WgDyID3aoil6OaEAusIfGPGLXQDCf` (cluster-scoped).
27. `ClusterRoleBinding/gitlab-prometheus-server` (cluster-scoped).
28. `ValidatingWebhookConfiguration/vgitlab.kb.io-cmgs7` (cluster-scoped).
29. `CustomResourceDefinition/gitlabs.apps.gitlab.com` (cluster-scoped).
30. `CustomResourceDefinition/runners.apps.gitlab.com` (cluster-scoped).

The gitlab-system namespace deletion includes its webservice, registry, toolbox,
sidekiq, Gitaly, PostgreSQL, Valkey, Garage, routes, services, Secrets, ConfigMaps,
service accounts, namespaced RBAC, and PVCs. Its full live inventory is recorded
in progress/evidence/script-first/gitlab-namespace-inventory.txt.

RHOAI, built-in SCCs, unrelated operators/namespaces, and Quay are retained.
Before deleting either CRD, the script refuses if any instances still exist.
It checks resource UIDs against the reviewed plan and stops if any were replaced.

Execution, only after approval of this exact list:

```sh
python3 scripts/teardown-gitlab.py --execute <reviewed-plan-sha256>
```

The local machine-readable plan is progress/evidence/script-first/gitlab-teardown-plan.json.
