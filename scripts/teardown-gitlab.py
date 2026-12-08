#!/usr/bin/env python3
"""Dry-run GitLab teardown. Execution permanently removes its 126Gi of PVC data."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def get(kind, name=None, namespace=None):
    args = ['oc', 'get', kind, '-o', 'json', '--ignore-not-found']
    if name: args.append(name)
    if namespace: args += ['-n', namespace]
    result = subprocess.run(args, capture_output=True)
    if result.returncode and b"doesn't have a resource type" in result.stderr:
        return None
    if result.returncode:
        raise SystemExit(result.stderr.decode())
    return json.loads(result.stdout) if result.stdout.strip() else None


def record(kind, name, ns=None):
    obj = get(kind, name, ns)
    return {'kind': kind, 'name': name, 'namespace': ns, 'uid': obj['metadata']['uid']} if obj else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', default='progress/evidence/script-first/gitlab-teardown-plan.json')
    p.add_argument('--execute', metavar='APPROVED_PLAN_SHA256')
    args = p.parse_args()
    path = Path(args.plan)
    if not args.execute:
        actions = []
        for kind, name, ns in [
            ('gitlab.apps.gitlab.com','gitlab','gitlab-system'),
            ('subscription.operators.coreos.com','gitlab-operator-kubernetes','gitlab-system'),
            ('clusterserviceversion.operators.coreos.com','gitlab-operator-kubernetes.v3.6.3','gitlab-system'),
            ('operatorgroup.operators.coreos.com','gitlab-system','gitlab-system'),
            ('namespace','gitlab-system',None),
        ]:
            item = record(kind, name, ns)
            if item: actions.append(item)
        cluster = get('clusterrole,clusterrolebinding,validatingwebhookconfiguration,mutatingwebhookconfiguration,crd')['items']
        extras = []
        for obj in cluster:
            m=obj['metadata']; labels=m.get('labels',{}); name=m['name']
            if labels.get('olm.owner.namespace')=='gitlab-system' or labels.get('olm.owner')=='gitlab-operator-kubernetes.v3.6.3' or name in ('gitlabs.apps.gitlab.com','runners.apps.gitlab.com','gitlab-runner-metrics-reader') or any(o.get('name') in ('gitlabs.apps.gitlab.com','runners.apps.gitlab.com') for o in m.get('ownerReferences',[])):
                extras.append({'kind':obj['kind'],'name':name,'namespace':None,'uid':m['uid']})
        # OLM should remove most of these; deletion is idempotent for leftovers.
        extras.sort(key=lambda r: (r['kind']=='CustomResourceDefinition',r['kind'],r['name']))
        actions += extras
        pvcs=get('pvc',namespace='gitlab-system') or {'items':[]}
        data={'schemaVersion':1,'warning':'PERMANENT: GitLab repositories, database, registry/object data and tokens will be erased; PVC reclaim policy Delete.', 'delete':actions,'pvcs':[{'name':o['metadata']['name'],'storage':o['spec']['resources']['requests']['storage'],'volume':o['spec'].get('volumeName')} for o in pvcs['items']], 'keep':['RHOAI and its operators/namespaces','built-in SCCs','OpenShift registry','Quay images','all other namespaces']}
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2)+'\n')
        print(path.read_text());print('DRY RUN ONLY. SHA256:',hashlib.sha256(path.read_bytes()).hexdigest());return
    if hashlib.sha256(path.read_bytes()).hexdigest()!=args.execute:raise SystemExit('Plan hash differs; obtain approval for a new dry run')
    data=json.loads(path.read_text())
    for item in data['delete']:
        kind,name,ns=item['kind'],item['name'],item['namespace']
        if ns and ns!='gitlab-system':raise SystemExit('Unexpected namespace in plan')
        live=get(kind,name,ns)
        if not live:continue
        if live['metadata']['uid']!=item['uid']:raise SystemExit('Object replaced after dry run; stop and re-review')
        if kind=='CustomResourceDefinition':
            instances=get(name)
            if instances and instances.get('items'):raise SystemExit('CRD still has instances; refusing deletion')
        command=['oc','delete',kind,name,'--wait=true','--timeout=300s']
        if ns:command+=['-n',ns]
        subprocess.run(command,check=True)
    print('GitLab and retired runner leftovers removed. Verify PV/cloud-volume reclamation.')


if __name__=='__main__':main()
