# MaaS and GitOps API verification

Discovered on RHOAI 3.5.4 / OpenShift 4.20.46. Environment-specific values belong
in the private `clusters/current` bootstrap, not in `gitops/`.

```sh
oc get csv -n redhat-ods-operator
oc api-resources | rg -i 'maas|argoproj|externalsecret|secretstore'
oc get deployment maas-api -n redhat-ai-gateway-infra -o yaml
oc get ingress.config.openshift.io cluster -o jsonpath='{.spec.domain}'
oc get gateway maas-default-gateway -n openshift-ingress -o yaml
oc get httproute maas-api-route -n redhat-ai-gateway-infra -o yaml
oc get notebook <dashboard-created-name> -n <project> -o yaml
oc get imagestreamtag datascience-maas:custom -n redhat-ods-applications \
  -o jsonpath='{.image.dockerImageReference}'
```

The installed MaaS HTTPRoute sends `/v1/models`, `/v1/subscriptions` and
`/v1/api-keys` directly to the API and rewrites `/maas-api` to `/`. Authenticated
read-only model/subscription requests returned 200. The configured maximum
API-key lifetime is 90 days. These checks did not create a key.

The [RHOAI 3.5 guide, section 1.16](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/pdf/govern_llm_access_with_models-as-a-service/Red_Hat_OpenShift_AI_Self-Managed-3.5-Govern_LLM_access_with_Models-as-a-Service-en-US.pdf)
describes administrator key creation for users, but shows no owner selector.
The [downstream 3.5 create handler](https://github.com/red-hat-data-services/models-as-a-service/blob/730e473deebff2bbbc26c1178d6d483c5264e670/maas-api/internal/api_keys/handler.go#L177)
accepts name, description, subscription, expiresIn and ephemeral; it passes the
authenticated user's username/groups to key creation. The
[upstream handler](https://github.com/opendatahub-io/models-as-a-service/blob/590470ee59dac37804e0d327e8184ef836a0a2ee/maas-api/internal/api_keys/handler.go#L563)
has the same ownership behavior. No supported delegated-create contract was
found. The installed image's source revision was unavailable, so these source
commits are reference evidence rather than an asserted exact image build match.

Decision: users create their own keys through the dashboard. No admin token,
impersonation, trusted-header workaround, provisioner or key-request resource is
part of this solution. Expiry requires a replacement key and workbench restart.

The [Kubernetes container API](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/#Container)
specifies that explicit `env` overrides `envFrom`, and runtime environment
overrides image defaults. A live synthetic-value probe confirmed both behaviors;
no real MaaS key was used or printed.

Argo configuration follows the upstream
[Git files generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Git/),
[ignore/sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/),
and operator [custom roles](https://argocd-operator.readthedocs.io/en/latest/usage/custom_roles/).
Use the approved custom roles instead of the operator's default namespace-admin
grants. PVC retention must include namespace retention to protect underlying data.

## Live tenant checks

After the user has added their own key through the dashboard and restarted the
workbench, run this against the disposable test tenant:

```sh
python scripts/validate-gitops-live.py user1-ds \
  --sync-and-heal --stop-test --check-inference
```

The script records variable presence with the key masked, checks model discovery
and chat HTTP responses without logging bodies, forces an Argo sync, introduces
a harmless display-name drift to trigger self-heal, and verifies that both
preserve the dashboard environment references. It stops the test Notebook,
verifies no pod is recreated across a sync and60seconds of observation, then
restores its previously running state. It is restricted to user1-ds/user2-ds.
Dashboard entry itself still requires separate UI evidence; an API-only change
is not evidence that the dashboard flow was tested.

Current validation status: portable manifests/guards and image refresh pass;
tenant sync, dashboard key entry, inference, self-heal and stopped-state tests
are pending. No automated key lifecycle tests apply to the self-service design.
