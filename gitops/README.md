# Workbench onboarding with GitOps

GitOps presets `MAAS_API_URL`. Each user creates their own MaaS key in the
OpenShift AI dashboard and adds `MAAS_API_KEY` as a Secret environment variable.
There is no key provisioner, admin key credential, or automatic rotation.

```mermaid
flowchart LR
  T[Tenant file] --> A[Argo Application]
  A --> N[Project and user access]
  A --> C[maas-config]
  A --> W[Notebook and retained PVC]
  C -->|envFrom| W
  U[User in dashboard] --> K[User-owned MaaS key]
  K --> S[Secret environment variable]
  S --> W
```

`tenants/example-user1.yaml` and `example-user2.yaml` show the tenant format and
are excluded from the default files generator. Never apply the placeholder bootstrap directly.
The current private bootstrap is local and gitignored at `../clusters/current/`;
it supplies the repository URL, selected tenant files and discovered gateway
origin. For validation it explicitly opts in the two public example files. Keep actual
cluster values outside this portable directory, even when the repository is
private. Never commit keys, repository credentials, or encrypted key manifests.
Real user identities must come from a private Git files source; keep the base
source in this public repository. The two generator/source URLs can differ.

## Onboard

1. Set up the approved Argo instance using `bootstrap/infrastructure/` and the
   local bootstrap instructions. This public repository uses anonymous Git reads;
   a private tenant source needs its own read-only credential. Review destination and namespace update
   permissions for each new project.
2. Copy the example into the private tenant directory and set `user`, `project`,
   `displayName`, and the workbench options. Only administrators should approve
   tenant changes. `small`, `medium`, and `large` mean 2 CPU/4Gi, 4 CPU/8Gi,
   and 8 CPU/16Gi respectively. Storage defaults in the example to 20Gi.
3. Resolve `imageStreamTag` in the RHOAI applications namespace, and put its
   immutable pull reference in `workbench.image`. The tag is dashboard metadata;
   the digest is the actual container image. Check both when changing an image.
4. Run `python scripts/validate-gitops-tenants.py <tenant-files>` and
   `python scripts/check-gitops-public.py` from the repository root, then commit
   the private tenant change. The files generator creates one Application per
   tenant, targeting the shared Kustomize base.
5. Wait for Synced/Healthy. The user creates a MaaS API key, copies it once,
   edits their workbench → **Environment variables** → adds a **Secret** with key
   `MAAS_API_KEY`, saves, and restarts if prompted.

The base Notebook was derived from a real dashboard-created RHOAI 3.5 Notebook.
It starts with `envFrom: [{configMapRef: {name: maas-config}}]`. A missing key
does not prevent startup; inference needs the user's manual key step.

## URL and environment ownership

The private bootstrap supplies `MAAS_API_URL` as an ApplicationSet generator
value and patches each project's `maas-config`. Discover the gateway listener
and HTTPRoute paths before choosing the value; the current deployment exposes
`/v1/models` directly, so its value is the gateway origin. Exact discovery
commands and API evidence are in `../docs/gitops-api-verification.md`.

ConfigMap values override image environment defaults. An explicit container
environment entry overrides the same name imported using `envFrom`; users can
therefore supply their own Secret-backed `MAAS_API_KEY`. Environment changes
take effect after a workbench restart. When the key expires, create a new one,
update the dashboard variable and restart. Key ownership and revocation remain
with the user.

After initial creation, Argo ignores the workbench container's **entire `env`
and `envFrom` fields** and respects those ignores during sync. This deliberately
preserves dashboard edits, including removal of an imported ConfigMap reference.
Image, resources, storage requests and other declared configuration remain
managed through Git. Webhook-injected proxy/volumes and the stop annotation are
also ignored, so self-heal preserves a user's stopped workbench.

An alternative URL design is runtime discovery into `maas-config`, with Argo
ignoring `/data/MAAS_API_URL`. It is not implemented: the private bootstrap owns
the value, avoiding a controller and conflicting writers.

## Offboard and troubleshoot

Delete the tenant file and commit. The Application and Notebook are removed;
the namespace and PVC are retained with `Prune=false,Delete=false`. Dashboard
Secrets are outside this Argo instance's managed resource types and remain in
the retained project. Review access, data retention, user-owned MaaS keys and
eventual project deletion separately. This flow does not revoke user keys.

- Missing `MAAS_API_KEY`: add the dashboard Secret environment variable and restart.
- Missing URL: check `maas-config`, then confirm the Notebook still imports it.
- `401`/`403`: check expiry, subscription access and the discovery/inference URL.
- `429`: wait for the limit to reset or ask the administrator about the tier.
- A stopped Notebook is Healthy with message `Stopped by user`; it stays stopped.

Never run an unmasked `env` dump in saved evidence. To check presence safely:

```sh
python - <<'PY'
import os
print('MAAS_API_URL=' + os.environ.get('MAAS_API_URL', '<missing>'))
print('MAAS_API_KEY=' + ('<set; masked>' if os.environ.get('MAAS_API_KEY') else '<missing>'))
PY
```
