#!/usr/bin/env python3
"""Inventory the retired runner stack; deletion requires the reviewed plan hash."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

NAMESPACES = ('gitlab-runner', 'gitlab-runner-jobs')


def oc(*args, allow_missing=False):
    command = ['oc', *args]
    if allow_missing:
        command.append('--ignore-not-found')
    return subprocess.check_output(command)


def get(kind, name, namespace=None):
    args = ['get', kind, name, '-o', 'json', '--ignore-not-found']
    if namespace:
        args += ['-n', namespace]
    result = subprocess.run(['oc', *args], capture_output=True)
    if result.returncode and b"doesn't have a resource type" in result.stderr:
        return None
    if result.returncode:
        raise SystemExit(result.stderr.decode())
    return json.loads(result.stdout) if result.stdout.strip() else None


def object_record(kind, name, namespace=None):
    value = get(kind, name, namespace)
    if not value:
        return None
    return {'kind': kind, 'name': name, 'namespace': namespace, 'uid': value['metadata']['uid']}


def plan():
    actions = []
    for kind, name, namespace in [
        ('runner.apps.gitlab.com', 'gitlab-runner', 'gitlab-runner'),
        ('rolebinding', 'gitlab-ci-use-gitlab-ci-build-scc', 'gitlab-runner-jobs'),
        ('role', 'use-gitlab-ci-build-scc', 'gitlab-runner-jobs'),
        ('rolebinding', 'gitlab-ci-use-nested-container-scc', 'gitlab-runner-jobs'),
        ('role', 'use-nested-container-scc', 'gitlab-runner-jobs'),
        ('scc', 'gitlab-ci-build', None),
        ('namespace', 'gitlab-runner-jobs', None),
        ('subscription.operators.coreos.com', 'gitlab-runner-operator', 'gitlab-runner'),
        ('clusterserviceversion.operators.coreos.com', 'gitlab-runner-operator.v1.54.1', 'gitlab-runner'),
        ('operatorgroup.operators.coreos.com', 'gitlab-runner', 'gitlab-runner'),
        ('namespace', 'gitlab-runner', None),
    ]:
        record = object_record(kind, name, namespace)
        if record:
            actions.append(record)
    inventories = {}
    for namespace in NAMESPACES:
        if get('namespace', namespace):
            inventories[namespace] = oc('get', 'all,role,rolebinding,sa,cm,secret,subscription,operatorgroup,csv,pvc,networkpolicy,egressfirewall', '-n', namespace, '-o', 'name').decode().splitlines()
    return {'schemaVersion': 1, 'keep': ['namespace/gitlab-system', 'GitLab and registry and persistent data', 'built-in SCCs'], 'delete': actions, 'namespaceContents': inventories, 'tokens': 'Not revoked by this script; inventory and approve identifiers separately.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', default='progress/evidence/script-first/teardown-plan.json')
    p.add_argument('--execute', metavar='REVIEWED_SHA256')
    args = p.parse_args()
    path = Path(args.plan)
    if not args.execute:
        data = plan()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + '\n')
        print(path.read_text())
        print('DRY RUN ONLY. Plan SHA256:', hashlib.sha256(path.read_bytes()).hexdigest())
        return
    if hashlib.sha256(path.read_bytes()).hexdigest() != args.execute:
        raise SystemExit('Plan hash mismatch; review a new dry run.')
    data = json.loads(path.read_text())
    for record in data['delete']:
        namespace = record['namespace']
        if namespace and namespace not in NAMESPACES:
            raise SystemExit('Plan includes an unexpected namespace')
        live = get(record['kind'], record['name'], namespace)
        if not live:
            continue
        if live['metadata']['uid'] != record['uid']:
            raise SystemExit('Resource was replaced since review; refusing deletion')
        command = ['delete', record['kind'], record['name'], '--wait=true', '--timeout=120s']
        if namespace:
            command += ['-n', namespace]
        # User must approve the displayed plan before invoking --execute.
        subprocess.run(['oc', *command], check=True)
    print('Retired runner stack removed; GitLab retained. Verify OLM-owned cluster RBAC cleanup separately.')


if __name__ == '__main__':
    main()
