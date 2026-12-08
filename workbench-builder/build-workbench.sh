#!/usr/bin/env bash
# Host Podman driver. No Kubernetes build job or elevated container is used.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname -- "$SCRIPT_DIR")"
CONFIG_FILE="${CONFIG_FILE:-$REPO_DIR/config/env.yaml}"
ENV_FILE=""
usage() {
  echo "Usage: $0 [--config env.yaml] [--env-file build.env] prepare|build|test|push|register|all RECIPE"
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CONFIG_FILE="$2"; shift 2;;
    --env-file) ENV_FILE="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) break;;
  esac
done
[[ $# -eq 2 ]] || { usage >&2; exit 2; }
ACTION="$1"; RECIPE="$2"
[[ "$RECIPE" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo 'Invalid recipe name' >&2; exit 2; }
RECIPE_DIR="$SCRIPT_DIR/recipes/$RECIPE"
[[ -f "$RECIPE_DIR/image.yaml" ]] || { echo "Unknown recipe: $RECIPE" >&2; exit 2; }
META=(python3 "$SCRIPT_DIR/lib/workbench.py")
# The helper accepts a fixed key allowlist and quotes every value with shlex.quote.
if [[ -n "$ENV_FILE" ]]; then env_settings="$("${META[@]}" env-file --path "$ENV_FILE")"; eval "$env_settings"; fi
build_settings="$("${META[@]}" settings --config "$CONFIG_FILE" --recipe "$RECIPE_DIR/image.yaml")"
eval "$build_settings"
export BASE_IMAGE CONNECTIVITY PACKAGE_MODE PREPARE_INDEX_URL INDEX_URL CA_BUNDLE RHOAI_NAMESPACE TARGET_REGISTRY BUILD_NETWORK MAAS_API_URL_DEFAULT
WORK_ROOT="${WORKBENCH_WORK_DIR:-$SCRIPT_DIR/.work}"
DIST_DIR="${WORKBENCH_DIST_DIR:-$SCRIPT_DIR/dist}"
mkdir -p "$WORK_ROOT/$RECIPE" "$DIST_DIR"
WORK_ROOT="$(cd -- "$WORK_ROOT" && pwd)"
DIST_DIR="$(cd -- "$DIST_DIR" && pwd)"
STATE="$WORK_ROOT/$RECIPE"
CONTEXT="$STATE/context"
# Serialize commands for the same recipe; separate recipes can run concurrently.
exec 9>"$STATE/.lock"
flock 9
AUTH_ARGS=(); [[ -z "${REGISTRY_AUTH_FILE:-}" ]] || AUTH_ARGS=(--authfile "$REGISTRY_AUTH_FILE")
CA_RUN=()
if [[ -n "$CA_BUNDLE" ]]; then
  CA_BUNDLE="$(realpath -- "$CA_BUNDLE")"
  export CA_BUNDLE
  [[ -f "$CA_BUNDLE" ]] || { echo 'CA_BUNDLE is not a file' >&2; exit 2; }
  CA_RUN=(-v "$CA_BUNDLE:/run/workbench-ca.pem:ro,Z" -e PIP_CERT=/run/workbench-ca.pem -e REQUESTS_CA_BUNDLE=/run/workbench-ca.pem)
fi

need_context() {
  [[ -f "$CONTEXT/manifest.json" ]] || { echo 'Run prepare, or unpack the verified recipe bundle into the context directory first.' >&2; exit 2; }
  "${META[@]}" verify --context "$CONTEXT"
  # A mirrored name may differ; its digest must be identical to the prepared base.
  python3 - "$CONTEXT/manifest.json" "$BASE_IMAGE" <<'PY'
import json,sys
m=json.load(open(sys.argv[1]))
assert m['base']['image'].split('@')[-1]==sys.argv[2].split('@')[-1], 'Base digest differs from prepared bundle'
PY
}
base_ready() {
  if ! podman image exists "$BASE_IMAGE"; then
    [[ "$CONNECTIVITY" != disconnected ]] || { echo "Load or mirror the pinned base first: $BASE_IMAGE" >&2; exit 2; }
    podman pull "${AUTH_ARGS[@]}" "$BASE_IMAGE"
  fi
}
prepare() {
  [[ "$CONNECTIVITY" == connected ]] || { echo 'prepare needs a connected staging host; transfer its completed bundle and base image into the air gap.' >&2; exit 2; }
  base_ready
  mkdir -p "$CONTEXT/recipe" "$CONTEXT/wheelhouse" "$CONTEXT/kiro"
  cp -a "$RECIPE_DIR/." "$CONTEXT/recipe/"
  podman image inspect "$BASE_IMAGE" > "$STATE/base-inspect.json"
  "${META[@]}" launcher --inspect "$STATE/base-inspect.json" --context "$CONTEXT"
  # Pip runs inside the exact target base, with that base's Python/glibc/arch.
  # Index URLs must be credential-free. Supply index credentials through a pip
  # config file secret when adapting authenticated private mirrors.
  podman run --rm --userns=keep-id --user "$(id -u):0" --entrypoint /bin/bash \
    -e HOME=/tmp -e PIP_DISABLE_PIP_VERSION_CHECK=1 -e PIP_INDEX_URL="$PREPARE_INDEX_URL" \
    "${CA_RUN[@]}" -v "$CONTEXT:/bundle:Z" "$BASE_IMAGE" -euo pipefail -c \
    'python -m pip download --no-cache-dir --only-binary=:all: --dest /bundle/wheelhouse -r /bundle/recipe/requirements.txt'
  "${META[@]}" kiro --context "$CONTEXT"
  if [[ "$RECIPE" == codeserver-kiro ]]; then
    podman run --rm --network=none --userns=keep-id --user "$(id -u):0" --entrypoint /bundle/kiro/kiro-cli \
      -e HOME=/tmp -v "$CONTEXT:/bundle:ro,Z" "$BASE_IMAGE" --version > "$CONTEXT/kiro-version.txt"
    cat "$CONTEXT/kiro-version.txt"
    python3 - "$CONTEXT/recipe/image.yaml" "$CONTEXT/kiro-version.txt" <<'PYCODE'
import sys,yaml
expected=yaml.safe_load(open(sys.argv[1]))['kiro']['version']
assert open(sys.argv[2]).read().strip()=='kiro-cli '+str(expected), 'Kiro version differs from the recipe pin'
PYCODE
    rm -f "$CONTEXT/kiro/kiro-cli"
  fi
  "${META[@]}" manifest --context "$CONTEXT"
  "${META[@]}" verify --context "$CONTEXT"
  tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$DIST_DIR/$RECIPE.tar.gz" -C "$CONTEXT" .
  (cd "$DIST_DIR" && sha256sum "$RECIPE.tar.gz" > "$RECIPE.tar.gz.sha256")
  echo "Prepared $DIST_DIR/$RECIPE.tar.gz"
}
need_built_context() {
  [[ -f "$STATE/built-manifest.sha256" ]] && [[ "$(cat "$STATE/built-manifest.sha256")" == "$(sha256sum "$CONTEXT/manifest.json" | cut -d' ' -f1)" ]] || {
    echo 'Build the current prepared context before test/push/register.' >&2; exit 2;
  }
}
image_ref() { cat "$STATE/local-image.txt"; }
image_id() { podman image inspect --format '{{.Id}}' "$(image_ref)"; }
build() {
  need_context
  base_ready
  local fingerprint local_image network
  fingerprint="$(sha256sum "$CONTEXT/manifest.json" | cut -c1-12)"
  local_image="localhost/workbench/$RECIPE:${IMAGE_TAG:-$fingerprint}-$PACKAGE_MODE"
  network=none
  local pip_secret
  pip_secret="$(mktemp "$STATE/pip-config.XXXXXX")"
  chmod 600 "$pip_secret"
  if [[ "$PACKAGE_MODE" == index ]]; then
    [[ -n "$INDEX_URL" ]] || { rm -f "$pip_secret"; echo 'INDEX_URL must name an explicitly configured internal mirror' >&2; exit 2; }
    python3 - "$INDEX_URL" <<'PY'
import sys,urllib.parse
u=urllib.parse.urlsplit(sys.argv[1])
assert u.scheme in ('https','http') and u.hostname and not u.username and not u.password, 'Invalid index URL'
assert u.hostname not in ('pypi.org','pypi.python.org','files.pythonhosted.org'), 'Index builds require an internal mirror; public indexes belong in prepare only'
PY
    printf '[global]\nindex-url = %s\ndisable-pip-version-check = true\n' "$INDEX_URL" > "$pip_secret"
    network="$BUILD_NETWORK"
  elif [[ "$PACKAGE_MODE" != wheelhouse ]]; then
    rm -f "$pip_secret"; echo 'PACKAGE_MODE must be wheelhouse or index' >&2; exit 2
  fi
  local build_args=(--pull=never --network="$network" --layers=false --secret "id=pip_config,src=$pip_secret" --build-arg "BASE_IMAGE=$BASE_IMAGE" --build-arg "PACKAGE_MODE=$PACKAGE_MODE" --build-arg "MAAS_API_URL_DEFAULT=$MAAS_API_URL_DEFAULT")
  if [[ -n "$CA_BUNDLE" ]]; then build_args+=(--secret "id=ca_bundle,src=$CA_BUNDLE"); fi
  # Capture build status before removing the temporary pip config.
  local status=0
  podman build "${build_args[@]}" -t "$local_image" -f "$CONTEXT/Containerfile" "$CONTEXT" || status=$?
  rm -f "$pip_secret"
  [[ "$status" -eq 0 ]] || return "$status"
  # Include the config digest so repeated builds never overwrite an immutable
  # registry tag with a different image, even if timestamps differ.
  local built_id immutable_image
  built_id="$(podman image inspect --format '{{.Id}}' "$local_image")"
  built_id="${built_id#sha256:}"
  immutable_image="$local_image-${built_id:0:12}"
  podman tag "$local_image" "$immutable_image"
  local_image="$immutable_image"
  printf '%s\n' "$local_image" > "$STATE/local-image.txt"
  printf '%s\n' "$network" > "$STATE/build-network.txt"
  podman image inspect --format '{{.Id}}' "$local_image" > "$STATE/built-image-id.txt"
  sha256sum "$CONTEXT/manifest.json" | cut -d' ' -f1 > "$STATE/built-manifest.sha256"
  echo "Built $local_image (network=$network)"
}
test_image() {
  need_context
  need_built_context
  rm -f "$STATE/test-report.json"
  local image tested_id uid volume container port status=0
  image="$(image_ref)"
  tested_id="$(podman image inspect --format '{{.Id}}' "$image")"
  uid="$((20000 + $(od -An -N2 -tu2 /dev/urandom) % 40000))"
  volume="workbench-test-$RECIPE-$$"
  container="workbench-test-$RECIPE-$$"
  podman volume create "$volume" >/dev/null
  # Only this new ephemeral test volume is made writable for a random UID.
  podman run --rm --network=none --user 0 --entrypoint /bin/sh -v "$volume:/workbench-home:Z" "$image" -c 'chmod 0777 /workbench-home'
  cleanup_test() { podman rm -f "$container" >/dev/null 2>&1 || true; podman volume rm "$volume" >/dev/null 2>&1 || true; }
  trap "$(printf 'podman rm -f %q >/dev/null 2>&1 || true; podman volume rm %q >/dev/null 2>&1 || true' "$container" "$volume")" EXIT
  podman run --rm --network=none --user "$uid:0" --entrypoint /bin/bash -e HOME=/opt/app-root/src \
    -e "IMPORT_MODULES=$IMPORT_MODULES" -v "$volume:/opt/app-root/src:Z" "$image" -euo pipefail -c '
      python -c '\''import importlib,os; [importlib.import_module(n) for n in os.environ["IMPORT_MODULES"].split(",")]; print("imports passed")'\''
      command -v curl
      if command -v jq; then jq --version; else python -m json.tool --help >/dev/null; fi
      if command -v kiro-cli >/dev/null; then kiro-cli --version; fi
    '
  local notebook_args=""
  if [[ "$SERVICE_KIND" == jupyter ]]; then
    # Reproduce the real RHOAI controller, including its explicit base_url.
    notebook_args="$(printf '%s\n' '--ServerApp.port=8888' "--ServerApp.token=''" "--ServerApp.password=''" '--ServerApp.base_url=/workbench-probe' '--ServerApp.quit_button=False')"
  fi
  podman run -d --name "$container" --user "$uid:0" -e HOME=/opt/app-root/src -e NB_PREFIX=/workbench-probe \
    -e "NOTEBOOK_ARGS=$notebook_args" -e JUPYTER_TOKEN= -e JUPYTER_PASSWORD= -p 127.0.0.1::8888 -v "$volume:/opt/app-root/src:Z" "$image" >/dev/null
  port="$(podman port "$container" 8888/tcp | head -1)"
  local ready=false
  for ((attempt=0; attempt<120; attempt++)); do
    if curl --silent --fail --location --max-time 2 "http://$port/workbench-probe/" -o "$STATE/http-response.html"; then ready=true; break; fi
    if [[ "$(podman inspect --format '{{.State.Running}}' "$container")" != true ]]; then break; fi
    sleep 2
  done
  if [[ "$ready" != true ]]; then podman logs "$container" >&2; echo 'Workbench did not answer at its NB_PREFIX on port 8888' >&2; return 1; fi
  if [[ "$SERVICE_KIND" == jupyter ]]; then
    curl --silent --show-error --fail --max-time 5 "http://$port/workbench-probe/api/status" -o "$STATE/jupyter-status.json"
  fi
  podman exec "$container" /bin/bash -euo pipefail -c '
    test -s "$HOME/README.md"
    cmp "$HOME/README.md" /opt/app-root/share/workbench-docs/README.md
    printf "\\nUSER-README-PRESERVED\\n" >> "$HOME/README.md"
  '
  podman restart "$container" >/dev/null
  podman exec "$container" /bin/bash -euo pipefail -c 'grep -q USER-README-PRESERVED "$HOME/README.md"'
  podman logs "$container" > "$STATE/runtime.log" 2>&1
  cleanup_test
  trap - EXIT
  python3 - "$STATE/test-report.json" "$tested_id" "$uid" "$PACKAGE_MODE" "$SERVICE_KIND" <<'PY'
import json,sys
json.dump({'imageId':sys.argv[2], 'uid':int(sys.argv[3]), 'group':0,'packageMode':sys.argv[4], 'importsNetwork':'none','readmeSeeded':True,'userReadmePreserved':True,'httpPrefix':'/workbench-probe/','port':8888,'controllerNotebookArgsTested':sys.argv[5]=='jupyter'},open(sys.argv[1],'w'),indent=2)
PY
  echo "Tests passed as UID $uid, group 0."
}
push() {
  need_context
  need_built_context
  local id target image_digest
  id="$(image_id)"
  python3 - "$STATE/test-report.json" "$id" <<'PY'
import json,sys
assert json.load(open(sys.argv[1]))['imageId']==sys.argv[2], 'Test this exact image before pushing'
PY
  local internal_domain
  internal_domain="$(python3 - "$CONFIG_FILE" <<'PYCODE'
import sys,yaml
print(yaml.safe_load(open(sys.argv[1])).get('cluster',{}).get('ingressDomain',''))
PYCODE
)"
  python3 "$SCRIPT_DIR/lib/audit-image.py" --image "$(image_ref)" --base "$BASE_IMAGE" --internal-domain "$internal_domain" --report "$STATE/image-audit.json"
  local local_ref
  local_ref="$(image_ref)"
  target="$TARGET_REGISTRY/$RECIPE:${local_ref##*:}"
  podman push "${AUTH_ARGS[@]}" --digestfile "$STATE/push.digest" "$(image_ref)" "docker://$target"
  image_digest="$(cat "$STATE/push.digest")"
  python3 - "$STATE/push-receipt.json" "$TARGET_REGISTRY/$RECIPE@$image_digest" "$id" "$target" <<'PY'
import json,sys
json.dump({'image':sys.argv[2],'imageId':sys.argv[3],'tag':sys.argv[4]},open(sys.argv[1],'w'),indent=2)
PY
  echo "Pushed $TARGET_REGISTRY/$RECIPE@$image_digest"
}
register() {
  need_context
  need_built_context
  python3 - "$STATE/push-receipt.json" "$(image_id)" <<'PY'
import json,sys
assert json.load(open(sys.argv[1]))['imageId']==sys.argv[2], 'Push receipt is for another image'
PY
  "${META[@]}" imagestream --recipe "$CONTEXT/recipe/image.yaml" --receipt "$STATE/push-receipt.json" --output "$STATE/imagestream.yaml"
  oc apply -f "$STATE/imagestream.yaml"
  echo "Registered $RECIPE:custom in $RHOAI_NAMESPACE by digest."
}
case "$ACTION" in
  prepare) prepare;; build) build;; test) test_image;; push) push;; register) register;;
  all) if [[ "$CONNECTIVITY" == connected ]]; then prepare; else need_context; fi; build; test_image; push; register;;
  *) usage >&2; exit 2;;
esac
