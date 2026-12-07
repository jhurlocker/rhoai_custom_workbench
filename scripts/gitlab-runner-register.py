#!/usr/bin/env python3
"""Reconcile a locked, protected runner for platform/workbench-builder only.

Administrative API access uses the pre-existing gitlab-root-pat Secret. Tokens
are passed only in memory and on stdin to oc; no credentials are logged. An old
group runner is paused and retained, never deleted. Re-running reconciles policy.
"""
import base64
import json
import pathlib
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import yaml


def oc(*args, payload=None):
    return subprocess.check_output(["oc", *args], input=payload)


def main():
    cfg = yaml.safe_load(pathlib.Path("config/env.yaml").read_text())
    url = "https://gitlab." + cfg["cluster"]["ingressDomain"] + "/api/v4"
    pat = json.loads(oc("-n", "gitlab-system", "get", "secret", "gitlab-root-pat", "-o", "json"))["data"]["token"]

    def api(method, path, data=None):
        request = urllib.request.Request(
            url + path, method=method,
            data=json.dumps(data).encode() if data is not None else None,
            headers={"PRIVATE-TOKEN": base64.b64decode(pat).decode(), "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
                return json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            # Never print a credential-bearing runner-creation response.
            raise SystemExit(f"GitLab {method} {path}: HTTP {error.code}") from None

    project = api("GET", "/projects/" + urllib.parse.quote("platform/workbench-builder", safe=""))
    project_id = project["id"]
    name = "workbench-builder protected build runner"
    runners = api("GET", f"/projects/{project_id}/runners?per_page=100")
    policy = {"locked": True, "run_untagged": False, "access_level": "ref_protected", "tag_list": "openshift,image-build"}
    # Migration: disable inherited group runners for this privileged build path.
    for runner in runners:
        if runner["runner_type"] == "group_type" and runner.get("description") == "OpenShift platform runner (kubernetes executor)":
            api("PUT", f'/runners/{runner["id"]}', {"paused": True, "access_level": "ref_protected", "run_untagged": False})
            print(f'Paused legacy group runner #{runner["id"]}; retained for audit.')
    matches = [r for r in runners if r["runner_type"] == "project_type" and r.get("description") == name]
    if len(matches) > 1:
        raise SystemExit("Multiple managed project runners found; refusing ambiguous reconciliation.")
    if matches:
        runner_id = matches[0]["id"]
        detail = api("GET", f"/runners/{runner_id}")
        if {p["id"] for p in detail["projects"]} != {project_id}:
            raise SystemExit("Runner is attached to additional projects; refusing to activate it.")
        secret = json.loads(oc("-n", "gitlab-runner", "get", "secret", "gitlab-runner-token", "-o", "json"))
        if secret["metadata"].get("annotations", {}).get("runner.gitlab.com/id") != str(runner_id):
            raise SystemExit("Token Secret does not identify this runner; refusing to reuse an unverified token.")
        api("PUT", f"/runners/{runner_id}", {**policy, "paused": False})
    else:
        runner = api("POST", "/user/runners", {**policy, "runner_type": "project_type", "project_id": project_id, "description": name, "maintenance_note": "Managed by rhoai_custom_workbench; ADR-013 provisional"})
        runner_id = runner["id"]
        secret = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "gitlab-runner-token", "namespace": "gitlab-runner", "annotations": {"runner.gitlab.com/id": str(runner_id)}}, "type": "Opaque", "data": {"runner-token": base64.b64encode(runner["token"].encode()).decode()}}
        oc("apply", "-f", "-", payload=json.dumps(secret).encode())
    detail = api("GET", f"/runners/{runner_id}")
    assert detail["runner_type"] == "project_type" and detail["locked"]
    assert not detail["run_untagged"] and detail["access_level"] == "ref_protected"
    assert {p["id"] for p in detail["projects"]} == {project_id}
    print(f'Runner #{runner_id}: locked, protected, tagged jobs only; sole project {project["path_with_namespace"]}.')


if __name__ == "__main__":
    main()
