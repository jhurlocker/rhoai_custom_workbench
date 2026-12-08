#!/usr/bin/env python3
"""Metadata, pinned documentation, and bundle utilities for the Bash build driver."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import ssl
import sys
import urllib.parse
import urllib.request
import zipfile

import yaml


def read_yaml(path):
    return yaml.safe_load(Path(path).read_text()) or {}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def dump(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    temp.replace(path)


def url_ok(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
        raise ValueError('Endpoint must be http(s), with credentials supplied separately')
    return url


def settings(args):
    cfg, recipe = read_yaml(args.config), read_yaml(args.recipe)
    base = recipe['baseImage']
    if not re.fullmatch(r'[^\s@]+@sha256:[a-f0-9]{64}', base):
        raise ValueError('Recipe baseImage must be pinned by sha256 digest')
    if recipe['rhoaiVersion'] != cfg['rhoai']['version']:
        raise ValueError('Recipe RHOAI version does not match environment')
    for line in (Path(args.recipe).parent / 'requirements.txt').read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and not re.fullmatch(r'[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+', line.strip()):
            raise ValueError('Requirements must contain exact name==version pins only')
    containerfile = (Path(args.recipe).parent / 'Containerfile').read_text()
    if re.search(r'\b(?:dnf|microdnf|yum)\s+', containerfile) and not (recipe.get('allowRpm') and cfg.get('mirror', {}).get('rpmRepoUrl')):
        raise ValueError('RPM installs require recipe allowRpm=true and a configured local rpmRepoUrl')
    connectivity = os.environ.get('CONNECTIVITY', cfg.get('connectivity', 'connected'))
    if connectivity not in ('connected', 'disconnected'):
        raise ValueError('CONNECTIVITY must be connected or disconnected')
    mirror = os.environ.get('MIRROR_REGISTRY', cfg.get('mirror', {}).get('registryHost', ''))
    if connectivity == 'disconnected':
        if not mirror:
            raise ValueError('Disconnected mode requires MIRROR_REGISTRY')
        base = cfg.get('mirror', {}).get('baseImages', {}).get(recipe['name']) or mirror.rstrip('/') + '/' + base.split('/', 1)[1]
        if not base.startswith(mirror.rstrip('/') + '/') or base.split('@')[-1] != recipe['baseImage'].split('@')[-1]:
            raise ValueError('Mirrored base must be inside MIRROR_REGISTRY and preserve the exact digest')
    build = cfg.get('build', {})
    values = {
        'BASE_IMAGE': base, 'CONNECTIVITY': connectivity,
        'PACKAGE_MODE': build.get('packageMode', 'wheelhouse'),
        'PREPARE_INDEX_URL': build.get('prepareIndexUrl', 'https://pypi.org/simple'),
        'INDEX_URL': build.get('indexUrl', ''), 'CA_BUNDLE': build.get('caBundle', ''),
        'RHOAI_NAMESPACE': cfg['rhoai']['applicationsNamespace'],
        'TARGET_REGISTRY': build['targetRegistry'], 'BUILD_NETWORK': build.get('buildNetwork', 'private'),
        'MAAS_API_URL_DEFAULT': build.get('maasApiUrlDefault', ''),
        'SERVICE_KIND': recipe['service'],
        'IMPORT_MODULES': ','.join(recipe['imports']),
    }
    for key, default in values.items():
        value = str(default) if key == 'BASE_IMAGE' else os.environ.get(key, str(default))
        if (key.endswith('_URL') or key == 'MAAS_API_URL_DEFAULT') and value:
            url_ok(value)
        print(f'{key}={shlex.quote(value)}')


def envfile(args):
    allowed = set('CONNECTIVITY MIRROR_REGISTRY PACKAGE_MODE PREPARE_INDEX_URL INDEX_URL CA_BUNDLE RHOAI_NAMESPACE TARGET_REGISTRY BUILD_NETWORK MAAS_API_URL_DEFAULT REGISTRY_AUTH_FILE IMAGE_TAG WORKBENCH_WORK_DIR WORKBENCH_DIST_DIR'.split())
    for line in Path(args.path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:]
        key, sep, value = line.partition('=')
        if not sep or key not in allowed:
            raise ValueError('Unknown key in env file')
        parts = shlex.split(value, comments=True)
        if len(parts) > 1:
            raise ValueError('Quote env file values containing spaces')
        print(f'export {key}={shlex.quote(parts[0] if parts else "")}')


def ssl_context():
    return ssl.create_default_context(cafile=os.environ.get('CA_BUNDLE') or None)


def launcher(args):
    image = json.loads(Path(args.inspect).read_text())[0]
    entrypoint = image['Config'].get('Entrypoint') or []
    cmd = image['Config'].get('Cmd') or []
    if isinstance(entrypoint, str) or isinstance(cmd, str):
        raise ValueError('Base Entrypoint/Cmd must be OCI argument arrays')
    context = Path(args.context)
    wrapper = '''#!/usr/bin/env bash
set -euo pipefail
# The base launcher adds both NOTEBOOK_BASE_URL and NOTEBOOK_ARGS to Jupyter's
# argv. RHOAI already supplies --ServerApp.base_url in NOTEBOOK_ARGS: only
# synthesize the environment fallback when that CLI option is absent.
if [[ -n "${NB_PREFIX:-}" && -z "${NOTEBOOK_BASE_URL:-}" ]] &&
   [[ ! "${NOTEBOOK_ARGS:-}" =~ (^|[[:space:]])--ServerApp[.]base_url(=|[[:space:]]|$) ]]; then
  export NOTEBOOK_BASE_URL="$NB_PREFIX"
fi
readme="${HOME:-/opt/app-root/src}/README.md"
if [[ ! -e "$readme" && ! -L "$readme" ]]; then
  # cp -n handles concurrent starts without replacing a user's file.
  cp -n /opt/app-root/share/workbench-docs/README.md "$readme"
fi
'''
    wrapper += 'exec ' + (' '.join(shlex.quote(a) for a in entrypoint) + ' ' if entrypoint else '') + '"$@"\n'
    (context / 'workbench-init.sh').write_text(wrapper)
    recipe = (context / 'recipe' / 'Containerfile').read_text()
    (context / 'Containerfile').write_text(recipe + '\n# Preserve the inspected base image default arguments.\nCMD ' + json.dumps(cmd) + '\n')
    dump(context / 'base-launch.json', {'image': os.environ['BASE_IMAGE'], 'imageId': image['Id'], 'architecture': image['Architecture'], 'entrypoint': entrypoint, 'cmd': cmd})


def kiro(args):
    recipe = read_yaml(Path(args.context) / 'recipe/image.yaml')
    dest = Path(args.context)
    if 'kiro' not in recipe:
        return
    launch = json.loads((dest / 'base-launch.json').read_text())
    arch = {'amd64': 'x86_64', 'arm64': 'aarch64'}.get(launch['architecture'])
    if not arch:
        raise ValueError('Kiro recipe supports amd64 and arm64 only')
    url = recipe['kiro']['archiveUrl'].format(arch=arch)
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname != 'desktop-release.q.us-east-1.amazonaws.com':
        raise ValueError('Kiro archive must come from the official installation-page host')
    archive = dest / 'kiro.zip'
    old_source = json.loads((dest / 'kiro-source.json').read_text()) if (dest / 'kiro-source.json').exists() else {}
    if not archive.exists() or old_source.get('url') != url:
        print('Downloading official Kiro glibc archive...', flush=True)
        temporary = archive.with_suffix('.part')
        with urllib.request.urlopen(url, context=ssl_context(), timeout=90) as response, temporary.open('wb') as output:
            shutil.copyfileobj(response, output)
        temporary.replace(archive)
    expected = recipe['kiro'].get('sha256', '')
    if isinstance(expected, dict):
        expected = expected.get(arch, '')
    if not re.fullmatch('[a-f0-9]{64}', str(expected)):
        raise ValueError('Record an approved Kiro archive sha256 for this architecture in image.yaml')
    if digest(archive) != expected:
        raise ValueError('Kiro archive checksum differs from the recipe pin')
    target = dest / 'kiro'
    target.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        binaries = [n for n in z.namelist() if n.endswith('/bin/kiro-cli') or n == 'kiro-cli' or n.endswith('/kiro-cli')]
        # Select the real executable rather than installer scripts.
        binaries = sorted(binaries, key=lambda n: ('/bin/' not in n, len(n)))
        if not binaries:
            raise ValueError('Official zip does not contain kiro-cli')
        (target / 'kiro-cli').write_bytes(z.read(binaries[0]))
        (target / 'kiro-cli').chmod(0o755)
    dump(dest / 'kiro-source.json', {'url': url, 'sha256': digest(archive), 'architecture': arch})


def manifest(args):
    root = Path(args.context)
    files = {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob('*')) if p.is_file() and p != root / 'manifest.json'}
    data = {'schemaVersion': 1, 'recipe': read_yaml(root / 'recipe/image.yaml')['name'], 'base': json.loads((root / 'base-launch.json').read_text()), 'docs': {'source': 'recipe-repository', 'path': 'recipe/README.md', 'sha256': digest(root / 'recipe/README.md')}, 'files': files}
    if (root / 'kiro-source.json').exists():
        data['kiro'] = json.loads((root / 'kiro-source.json').read_text())
        data['kiro']['version'] = (root / 'kiro-version.txt').read_text().strip()
    dump(root / 'manifest.json', data)


def verify(args):
    root = Path(args.context)
    data = json.loads((root / 'manifest.json').read_text())
    if any(p.is_symlink() for p in root.rglob('*')):
        raise ValueError('Bundle must not contain symbolic links')
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p != root / 'manifest.json'}
    if actual != set(data['files']):
        raise ValueError('Bundle file inventory differs from its manifest; run prepare again')
    for name, expected in data['files'].items():
        path = root / name
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or digest(path) != expected:
            raise ValueError(f'Bundle checksum/path verification failed: {name}')
    print('Bundle checksums verified.')


def imagestream(args):
    recipe = read_yaml(args.recipe)
    receipt = json.loads(Path(args.receipt).read_text())
    image = receipt['image']
    if not re.fullmatch(r'[^\s@]+@sha256:[a-f0-9]{64}', image):
        raise ValueError('Registration requires a pushed digest receipt')
    deps = []
    for line in (Path(args.recipe).parent / 'requirements.txt').read_text().splitlines():
        if line.strip() and not line.startswith('#'):
            name, version = line.split('==')
            deps.append({'name': name, 'version': version})
    annotations = {'opendatahub.io/notebook-image-name': recipe['displayName'], 'opendatahub.io/notebook-image-desc': recipe['description'], 'opendatahub.io/notebook-image-order': str(recipe['order']), 'opendatahub.io/recommended-accelerators': json.dumps(recipe['recommendedAccelerators'])}
    obj = {'apiVersion': 'image.openshift.io/v1', 'kind': 'ImageStream', 'metadata': {'name': recipe['name'], 'namespace': os.environ['RHOAI_NAMESPACE'], 'labels': {'opendatahub.io/notebook-image': 'true', 'opendatahub.io/dashboard': 'true', 'app.opendatahub.io/workbenches': 'true'}, 'annotations': annotations}, 'spec': {'tags': [{'name': 'custom', 'from': {'kind': 'DockerImage', 'name': image}, 'importPolicy': {'insecure': False}, 'referencePolicy': {'type': 'Source'}, 'annotations': {'opendatahub.io/notebook-software': json.dumps(recipe['software']), 'opendatahub.io/notebook-python-dependencies': json.dumps(deps)}}]}}
    Path(args.output).write_text(yaml.safe_dump(obj, sort_keys=False))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    for name, options in {'settings': ['config', 'recipe'], 'env-file': ['path'], 'launcher': ['inspect', 'context'], 'kiro': ['context'], 'manifest': ['context'], 'verify': ['context'], 'imagestream': ['recipe', 'receipt', 'output']}.items():
        p = sub.add_parser(name)
        for option in options:
            p.add_argument('--' + option, required=True)
    args = parser.parse_args()
    {'settings': settings, 'env-file': envfile, 'launcher': launcher, 'kiro': kiro, 'manifest': manifest, 'verify': verify, 'imagestream': imagestream}[args.command](args)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        raise SystemExit(str(error)) from None
