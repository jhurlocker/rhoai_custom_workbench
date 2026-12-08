"""Safety and interoperability checks beyond parsing the implementation."""
import contextlib
import io
import yaml
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

LIB=Path(__file__).resolve().parents[1]/'lib/workbench.py'
spec=importlib.util.spec_from_file_location('workbench',LIB); wb=importlib.util.module_from_spec(spec);spec.loader.exec_module(wb)
class Args:
    def __init__(self,**kw):self.__dict__.update(kw)

class MetadataTests(unittest.TestCase):
    def test_tampered_bundle_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'recipe').mkdir();(root/'recipe/image.yaml').write_text('name: sample\n');(root/'recipe/README.md').write_text('readme')
            (root/'base-launch.json').write_text('{}')
            wb.manifest(Args(context=d));wb.verify(Args(context=d))
            (root/'recipe/README.md').write_text('modified')
            with self.assertRaises(ValueError):wb.verify(Args(context=d))
    def test_unlisted_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'recipe').mkdir();(root/'recipe/image.yaml').write_text('name: sample\n');(root/'recipe/README.md').write_text('readme');(root/'base-launch.json').write_text('{}')
            wb.manifest(Args(context=d));(root/'unexpected').write_text('payload')
            with self.assertRaises(ValueError):wb.verify(Args(context=d))
    def test_launcher_preserves_argv_and_cmd(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'recipe').mkdir();(root/'recipe/Containerfile').write_text('FROM unused\n')
            image={'Id':'sha256:fake','Architecture':'amd64','Config':{'Entrypoint':['/bin/echo','arg with spaces'], 'Cmd':['default arg']}}
            (root/'inspect.json').write_text(json.dumps([image]))
            with patch.dict(os.environ,{'BASE_IMAGE':'registry/image@sha256:'+'0'*64}):wb.launcher(Args(inspect=root/'inspect.json',context=d))
            text=(root/'workbench-init.sh').read_text();self.assertIn("exec /bin/echo 'arg with spaces' \"$@\"",text)
            self.assertIn('CMD ["default arg"]',(root/'Containerfile').read_text())
    def test_env_file_does_not_execute_shell(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'build.env';path.write_text('INDEX_URL="$(touch /tmp/workbench-should-not-exist)"\n')
            out=subprocess.check_output(['python3',str(LIB),'env-file','--path',str(path)],text=True)
            self.assertIn("'$(touch /tmp/workbench-should-not-exist)'",out)
            path.write_text('UNKNOWN=1\n')
            with self.assertRaises(ValueError):wb.envfile(Args(path=path))
    def test_disconnected_base_mapping_and_override_guard(self):
        cfg=wb.read_yaml(LIB.parents[2]/'config/env.yaml')
        recipe=LIB.parents[1]/'recipes/datascience-maas/image.yaml'
        cfg['connectivity']='disconnected';cfg['mirror']['registryHost']='mirror.example.com'
        with tempfile.TemporaryDirectory() as d:
            config=Path(d)/'env.yaml';config.write_text(yaml.safe_dump(cfg))
            output=io.StringIO()
            with patch.dict(os.environ,{'BASE_IMAGE':'docker.io/unpinned:latest'},clear=False),contextlib.redirect_stdout(output):
                wb.settings(Args(config=config,recipe=recipe))
            self.assertIn('BASE_IMAGE=mirror.example.com/rhoai/',output.getvalue())
            self.assertNotIn('unpinned',output.getvalue())
            cfg['mirror']['baseImages']={'datascience-maas':'mirror.example.com/rhoai/image@sha256:'+'0'*64}
            config.write_text(yaml.safe_dump(cfg))
            with self.assertRaises(ValueError):wb.settings(Args(config=config,recipe=recipe))
    def test_symlink_payload_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'manifest.json').write_text('{"files":{}}');(root/'link').symlink_to('/tmp',target_is_directory=True)
            with self.assertRaises(ValueError):wb.verify(Args(context=d))
    def test_public_readmes_have_placeholders_only(self):
        for p in LIB.parents[1].glob('recipes/*/README.md'):
            text=p.read_text();self.assertNotIn('sandbox5432',text);self.assertNotIn('opentlc.com',text);self.assertNotIn('glpat-',text)

if __name__=='__main__':unittest.main()
