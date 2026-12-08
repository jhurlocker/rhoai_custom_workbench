#!/usr/bin/env python3
"""Audit added image layers/config without ever printing matched secret material."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

p=argparse.ArgumentParser();p.add_argument('--image',required=True);p.add_argument('--base',required=True);p.add_argument('--report',required=True);p.add_argument('--internal-domain',default='');a=p.parse_args()
def inspect(ref):return json.loads(subprocess.check_output(['podman','image','inspect',ref]))[0]
image,base=inspect(a.image),inspect(a.base)
if image['RootFS']['Layers'][:len(base['RootFS']['Layers'])] != base['RootFS']['Layers']:
    raise SystemExit('Image is not derived from the expected pinned base; refusing an incomplete audit')
patterns=[re.compile(rb'(?:glpat-|glrt-|sk-oai-)[A-Za-z0-9_-]{16,}'),re.compile(rb'(?:AKIA|ASIA)[A-Z0-9]{16}'),re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')]
known=[]
# Compare only the host's Quay credential bytes, in memory; never copy or log them.
paths=[os.environ.get('REGISTRY_AUTH_FILE',''),str(Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))/'containers/auth.json'),str(Path.home()/'.config/containers/auth.json'),str(Path.home()/'.docker/config.json')]
for name in paths:
    if not name or not Path(name).is_file():continue
    cfg=json.loads(Path(name).read_text());auth=cfg.get('auths',{}).get('quay.io',{})
    if auth.get('auth'):
        raw=base64.b64decode(auth['auth']);password=raw.partition(b':')[2]
        known.extend([x for x in (auth['auth'].encode(),password) if len(x)>=12])
    if auth.get('identitytoken'):known.append(auth['identitytoken'].encode())
findings=[]
def scan(data,where,text=True):
    if any(secret in data for secret in known):findings.append({'location':where,'reason':'matches host Quay credential bytes'})
    if text:
        if any(pattern.search(data) for pattern in patterns):findings.append({'location':where,'reason':'credential/private-key pattern'})
        if a.internal_domain and a.internal_domain.encode() in data:findings.append({'location':where,'reason':'internal cluster hostname'})
config=json.dumps({'Env':image['Config'].get('Env'),'Labels':image['Config'].get('Labels'),'Entrypoint':image['Config'].get('Entrypoint'),'Cmd':image['Config'].get('Cmd')}).encode();scan(config,'image configuration')
new_files=0;new_layers=0
report_path=Path(a.report);report_path.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='image-audit-',dir=report_path.parent) as directory:
    archive=Path(directory)/'image.tar'
    subprocess.run(['podman','save','--format=docker-archive','--output',str(archive),a.image],check=True,stdout=subprocess.DEVNULL)
    with tarfile.open(archive) as outer:
        manifest=json.load(outer.extractfile('manifest.json'))[0]
        image_config=json.load(outer.extractfile(manifest['Config']))
        for history in image_config.get('history',[])[len(base.get('History',[])):]:scan(json.dumps(history).encode(),'new build history')
        layers=manifest['Layers'][len(base['RootFS']['Layers']):]
        for layer in layers:
            new_layers+=1
            with tarfile.open(fileobj=outer.extractfile(layer),mode='r|*') as contents:
                for member in contents:
                    if not member.isfile():continue
                    new_files+=1
                    name=member.name.lstrip('./')
                    if any(name.endswith(s) for s in ['.docker/config.json','.config/containers/auth.json','.git-credentials','.kube/config','.aws/credentials','id_rsa','id_ed25519']):
                        findings.append({'location':name,'reason':'credential file in added layer'})
                    source=contents.extractfile(member)
                    # Binary assets are checked for exact known credentials;
                    # text also receives structural secret/hostname checks.
                    is_text=Path(name).suffix in ('.py','.sh','.json','.yaml','.yml','.md','.txt','.cfg','.conf','.pem','.key') or member.size<4096
                    if is_text:
                        scan(source.read(),name)
                    elif known:
                        tail=b'';overlap=max(map(len,known))
                        while chunk:=source.read(1024*1024):
                            scan(tail+chunk,name,False);tail=chunk[-overlap:]
# Check common private credential locations in the final filesystem too.
script='''import json,os; paths=["/root/.docker/config.json","/root/.config/containers/auth.json","/root/.git-credentials","/root/.kube/config","/root/.aws/credentials","/opt/app-root/src/.docker/config.json","/opt/app-root/src/.git-credentials","/opt/app-root/src/.kube/config","/opt/app-root/src/.aws/credentials"]; print(json.dumps([p for p in paths if os.path.isfile(p)]))'''
paths=json.loads(subprocess.check_output(['podman','run','--rm','--network=none','--user','0','--entrypoint','python',a.image,'-c',script]))
for name in paths:findings.append({'location':name,'reason':'credential file present in final filesystem'})
report={'imageId':image['Id'],'baseImage':a.base,'addedLayersScanned':new_layers,'addedFilesScanned':new_files,'hostQuayCredentialComparison':bool(known),'configurationChecked':True,'credentialPathsChecked':True,'findings':findings,'passed':not findings}
report_path.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='baseImage'},indent=2))
if findings:raise SystemExit('Image audit failed; do not publish this image.')
