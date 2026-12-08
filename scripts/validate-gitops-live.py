#!/usr/bin/env python3
"""Exercise the two disposable tenant workbenches without exposing key values."""
import argparse
import datetime
import hashlib
import json
import subprocess
import time
import uuid


def oc(*args):
    result = subprocess.run(["oc", *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("OpenShift command failed; inspect the resource directly")
    return result.stdout


def get(kind, name, namespace):
    return json.loads(oc("get", kind, name, "-n", namespace, "-o", "json"))


def wait_for(check, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(3)
    raise RuntimeError("Timed out waiting for validation condition")


def environment_fingerprint(notebook, name):
    container = next(c for c in notebook["spec"]["template"]["spec"]["containers"] if c["name"] == name)
    for item in container.get("env", []):
        if item["name"] == "MAAS_API_KEY" and item.get("value"):
            raise RuntimeError("MAAS_API_KEY must use a Secret reference")
    env = {field: container.get(field, []) for field in ("env", "envFrom")}
    return hashlib.sha256(json.dumps(env, sort_keys=True).encode()).hexdigest()


def sync(application):
    request_id = str(uuid.uuid4())
    operation = {"operation": {"info": [{"name": "validation-id", "value": request_id}], "sync": {}}}
    oc("patch", "application", application, "-n", "maas-gitops", "--type=merge", "-p", json.dumps(operation))

    def finished():
        state = get("application", application, "maas-gitops").get("status", {}).get("operationState", {})
        matches = any(i.get("value") == request_id for i in state.get("operation", {}).get("info", []))
        if matches and state.get("phase") in ("Failed", "Error"):
            raise RuntimeError("Argo sync failed")
        return matches and state.get("phase") == "Succeeded"

    wait_for(finished)


POD_CHECK = r'''
import json, os, urllib.request, urllib.error
url, key = os.environ.get("MAAS_API_URL", ""), os.environ.get("MAAS_API_KEY", "")
result = {"MAAS_API_URL": "<set>" if url else "<missing>",
          "MAAS_API_KEY": "<set; masked>" if key else "<missing>"}
if not url or not key:
    print(json.dumps(result)); raise SystemExit(2)
if os.environ.get("CHECK_INFERENCE") == "true":
    try:
        request = urllib.request.Request(url.rstrip("/") + "/v1/models",
                                         headers={"Authorization": "Bearer " + key})
        with urllib.request.urlopen(request, timeout=30) as response:
            result["modelsHttp"] = response.status
            models = json.load(response)["data"]
        model = next(m for m in models if m.get("ready", True) and m.get("url"))
        body = json.dumps({"model": model["id"], "messages": [
            {"role": "user", "content": "Say hello in one sentence."}], "max_tokens": 100}).encode()
        request = urllib.request.Request(model["url"].rstrip("/") + "/v1/chat/completions",
            data=body, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=90) as response:
            result["chatHttp"] = response.status
            result["chatHasContent"] = bool(json.load(response)["choices"][0]["message"]["content"])
    except urllib.error.HTTPError as error:
        print(json.dumps({**result, "httpError": error.code})); raise SystemExit(3)
    except Exception:
        print(json.dumps({**result, "error": "InferenceCheckFailed"})); raise SystemExit(4)
print(json.dumps(result))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=("user1-ds", "user2-ds"))
    parser.add_argument("--workbench", default="datascience-maas")
    parser.add_argument("--sync-and-heal", action="store_true")
    parser.add_argument("--stop-test", action="store_true")
    parser.add_argument("--check-inference", action="store_true")
    args = parser.parse_args()
    ns, name, app = args.project, args.workbench, "maas-" + args.project
    notebook = get("notebook", name, ns)
    baseline = environment_fingerprint(notebook, name)
    result = {"project": ns}
    command = ["exec", name + "-0", "-n", ns, "-c", name, "--", "env",
               "CHECK_INFERENCE=" + str(args.check_inference).lower(), "python", "-c", POD_CHECK]
    # A failed remote check still returns only sanitized output; no key or HTTP body.
    remote = subprocess.run(["oc", *command], text=True, capture_output=True)
    if remote.returncode:
        # Never expose oc stderr, command traces, or malformed stdout as evidence.
        try:
            result["environment"] = json.loads(remote.stdout)
        except ValueError:
            result["environment"] = {"error": "PodCheckFailed"}
        print(json.dumps(result))
        raise RuntimeError("Workbench key/environment/inference validation failed")
    result["environment"] = json.loads(remote.stdout)
    if args.sync_and_heal:
        sync(app)
        if environment_fingerprint(get("notebook", name, ns), name) != baseline:
            raise RuntimeError("Argo sync changed dashboard environment")
        display = notebook["metadata"]["annotations"]["openshift.io/display-name"]
        drift = {"metadata": {"annotations": {"openshift.io/display-name": "validation-drift"}}}
        oc("patch", "notebook", name, "-n", ns, "--type=merge", "-p", json.dumps(drift))
        try:
            wait_for(lambda: get("notebook", name, ns)["metadata"]["annotations"].get("openshift.io/display-name") == display)
        finally:
            current = get("notebook", name, ns)["metadata"]["annotations"].get("openshift.io/display-name")
            if current == "validation-drift":
                restore = [{"op": "test", "path": "/metadata/annotations/openshift.io~1display-name", "value": current},
                           {"op": "replace", "path": "/metadata/annotations/openshift.io~1display-name", "value": display}]
                oc("patch", "notebook", name, "-n", ns, "--type=json", "-p", json.dumps(restore))
        if environment_fingerprint(get("notebook", name, ns), name) != baseline:
            raise RuntimeError("Argo self-heal changed dashboard environment")
        result["syncPreservedEnvironment"] = result["selfHealPreservedEnvironment"] = True
    if args.stop_test:
        if "kubeflow-resource-stopped" in notebook["metadata"].get("annotations", {}):
            raise RuntimeError("Start the disposable test workbench before this stop test")
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        patch = {"metadata": {"annotations": {"kubeflow-resource-stopped": stamp}}}
        oc("patch", "notebook", name, "-n", ns, "--type=merge", "-p", json.dumps(patch))
        try:
            def stopped():
                return (get("statefulset", name, ns)["spec"].get("replicas") == 0 and
                        not oc("get", "pod", name + "-0", "-n", ns, "--ignore-not-found", "-o", "name").strip())

            wait_for(stopped)
            sync(app)
            # Observe beyond Argo's default self-heal interval.
            for _ in range(12):
                current = get("notebook", name, ns)
                if current["metadata"].get("annotations", {}).get("kubeflow-resource-stopped") != stamp:
                    raise RuntimeError("Argo removed stopped annotation")
                if current.get("status", {}).get("readyReplicas", 0):
                    raise RuntimeError("Stopped workbench restarted")
                if not stopped():
                    raise RuntimeError("Stopped workbench recreated a pod")
                time.sleep(5)
            result["stayedStoppedAfterSync"] = True
        finally:
            current = get("notebook", name, ns)["metadata"].get("annotations", {}).get("kubeflow-resource-stopped")
            if current == stamp:
                restore = [{"op": "test", "path": "/metadata/annotations/kubeflow-resource-stopped", "value": stamp},
                           {"op": "remove", "path": "/metadata/annotations/kubeflow-resource-stopped"}]
                oc("patch", "notebook", name, "-n", ns, "--type=json", "-p", json.dumps(restore))
                wait_for(lambda: get("notebook", name, ns).get("status", {}).get("readyReplicas", 0) > 0)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
