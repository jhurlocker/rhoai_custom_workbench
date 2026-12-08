# GitOps permissions review

Status: operator installation approved and completed; the custom grants below
were explicitly approved and applied.

The installed OpenShift GitOps Operator is 1.22.5. Its default Argo instance is
disabled. The dedicated instance is `maas` in `maas-gitops`.

Portable copies now live under `gitops/bootstrap/infrastructure/` (moved unchanged
from the local paths presented during approval):

| File | Effect |
|---|---|
| `controller-rbac.yaml` | Three custom ClusterRoles and one ClusterRoleBinding, detailed below |
| `operator.yaml` | Final Subscription selects the custom roles for managed namespaces and enables this instance for cluster resources |
| `argocd.yaml` | Disable generated default cluster roles, exclude Secrets from the instance's resource cache, configure Notebook health and OpenShift SSO |
| `project.yaml` | Restrict Applications to this repository, `user1-ds`/`user2-ds`, and the four required resource kinds |

`maas-namespace-bootstrap` binds only the application-controller ServiceAccount.
It grants namespace creation and namespace metadata reads cluster-wide, patch
and update on **only** `user1-ds` and `user2-ds`, and read access to CRD schemas.
It grants no namespace deletion. Kubernetes cannot restrict `create` with
`resourceNames`: namespace creation is consequently not limited to those two
names by RBAC. The Argo AppProject limits permitted destinations, but does not
constrain a compromised ServiceAccount using Kubernetes directly.

`maas-tenant-controller` is bound by the operator **inside** namespaces labelled
`argocd.argoproj.io/managed-by: maas-gitops`. It permits ConfigMap and Notebook
reconciliation, PVC creation/update without deletion, RoleBinding reconciliation,
and binding the existing `edit` role. Binding `edit` is necessary to grant the
tenant access, and also means this identity could grant namespace edit rights
to another subject. Pod, Service, Event and StatefulSet access is read-only.
There are no direct Secret permissions or MaaS permissions.

`maas-tenant-viewer` gives the Argo server read access to those resource types
in managed namespaces, excluding Secrets. Neither tenant role is bound
cluster-wide. The operator's custom-role environment settings replace its
usual namespace-admin grants. These settings apply to this operator installation;
discovery found no pre-existing Argo instances to affect.

The dedicated Argo instance still requires its normal operator-created control
plane permissions inside `maas-gitops`, including access to its own repository
credential Secrets. Never label unrelated namespaces as managed by this instance.

The role manifests passed server-side dry-run. The instance schema was checked
against the newly installed CRD. The approved custom grants have been applied.
Verify effective permissions with `oc auth can-i --as=system:serviceaccount:...`
before enabling tenant sync, including denied Secret access, PVC deletion, and
unrelated namespace modification.

For another tenant, review and extend the destination and namespace-update
allowlists in the private bootstrap as well as adding its tenant file.

Implementation finding: selecting custom managed-namespace roles also replaces
the operator's normal control-plane bindings. An attempted additional role was
rejected by automatic approval review because that Secret permission was not
covered by the earlier approval; nothing from that attempt was applied.

A narrower proposal is `control-plane-rbac.yaml`: a Role and RoleBinding only
in `maas-gitops`, for the Argo controller and server. It grants read-only
ConfigMap/Secret access (needed for private repository credentials and settings),
Argo Application/AppProject/ApplicationSet CRUD, and Event read/create/patch.
It cannot create, update or delete Secrets, nor read any tenant Secret. This
additional access was explicitly approved and applied.

The repository remains public by user decision. Real bootstrap overrides are
ignored locally under clusters/current; no repository credentials are required
for anonymous Git reads. Public example identities are test aliases only.
