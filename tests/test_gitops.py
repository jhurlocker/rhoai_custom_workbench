import copy
import importlib.util
import pathlib
import subprocess
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load("public_guard", "scripts/check-gitops-public.py")
model = load("tenant_model", "scripts/validate-gitops-tenants.py")


class GitOpsSecurityTests(unittest.TestCase):
    def test_portable_source_and_canary_detection(self):
        self.assertEqual(guard.check(), [])
        for value in ("opentlc", "sandbox", "sk-oai-not-a-key", "glpat-not-a-token",
                      "https://maas.private.corp", "maas.internal", "10.20.30.40"):
            with self.subTest(value=value):
                self.assertTrue(guard.reasons(value))
        self.assertFalse(guard.reasons("https://<maas-gateway> kubeflow.org registry.redhat.io"))

    def test_tenant_validation_blocks_bad_input_and_unpinned_image(self):
        tenant = yaml.safe_load((ROOT / "gitops/tenants/example-user1.yaml").read_text())
        model.validate(tenant)
        for section, field, value in ((None, "project", "openshift-config"),
                                      (None, "project", "../../other"),
                                      ("workbench", "size", "anything"),
                                      ("workbench", "image", "image:latest"),
                                      ("workbench", "name", "bad/name")):
            bad = copy.deepcopy(tenant)
            (bad[section] if section else bad)[field] = value
            with self.assertRaises(ValueError):
                model.validate(bad)
        tenant["maas"] = {"subscription": "retired-automation"}
        with self.assertRaises(ValueError):
            model.validate(tenant)

    def test_retention_and_initial_environment_in_rendered_base(self):
        output = subprocess.check_output(["oc", "kustomize", str(ROOT / "gitops/base")], text=True)
        objects = list(yaml.safe_load_all(output))
        self.assertEqual({o["kind"] for o in objects},
                         {"Namespace", "RoleBinding", "ConfigMap", "PersistentVolumeClaim", "Notebook"})
        for obj in objects:
            if obj["kind"] in ("Namespace", "PersistentVolumeClaim"):
                self.assertEqual(obj["metadata"]["annotations"]["argocd.argoproj.io/sync-options"],
                                 "Prune=false,Delete=false")
        notebook = next(o for o in objects if o["kind"] == "Notebook")
        self.assertNotIn("status", notebook)
        self.assertNotIn("resourceVersion", notebook["metadata"])
        containers = notebook["spec"]["template"]["spec"]["containers"]
        self.assertEqual(len(containers), 1)
        self.assertEqual(containers[0]["envFrom"], [{"configMapRef": {"name": "maas-config"}}])

    def test_dashboard_fields_ignored_but_image_stays_managed(self):
        appset = yaml.safe_load((ROOT / "gitops/bootstrap/applicationset.yaml").read_text())
        git = appset["spec"]["generators"][0]["git"]
        self.assertTrue(any(f.get("exclude") and "example-" in f["path"] for f in git["files"]))
        app = appset["spec"]["template"]["spec"]
        self.assertIn("RespectIgnoreDifferences=true", app["syncPolicy"]["syncOptions"])
        ignored = app["ignoreDifferences"][0]
        self.assertIn("/metadata/annotations/kubeflow-resource-stopped", ignored["jsonPointers"])
        expressions = ignored["jqPathExpressions"]
        self.assertTrue(any(e.endswith("| .env") for e in expressions))
        self.assertTrue(any(e.endswith("| .envFrom") for e in expressions))
        self.assertFalse(any(e.endswith("| .image") or e == ".spec.template.spec.containers" for e in expressions))


if __name__ == "__main__":
    unittest.main()
