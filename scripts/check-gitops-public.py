#!/usr/bin/env python3
"""Fail without echoing matches when portable GitOps source contains private data."""
import ipaddress
import pathlib
import re
import sys
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1] / "gitops"
ALLOWED = {
    "argoproj.io", "argocd.argoproj.io", "kubeflow.org", "opendatahub.io",
    "notebooks.opendatahub.io", "rbac.authorization.k8s.io",
    "kustomize.config.k8s.io", "networking.k8s.io", "kubernetes.io",
    "kubernetes.default.svc", "openshift.io", "security.openshift.io",
    "registry.redhat.io", "quay.io",
    "operators.coreos.com", "apiextensions.k8s.io",
}
DOMAIN = re.compile(r"(?<![\w.-])(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|ai|edu|gov|cloud|internal|local|svc|test|example)(?![\w.-])", re.I)


def reasons(text):
    found = set()
    if any(word in text.lower() for word in ("opentlc", "sandbox", "sk-oai-", "glpat-")):
        found.add("blocked marker")
    # Inspect every URL, including domains with uncommon TLDs.
    for url in re.findall(r"https?://[^\s\"']+", text):
        host = urlsplit(url).hostname or ""
        if host and "<" not in host and host not in ALLOWED:
            found.add("unapproved URL host")
    for host in DOMAIN.findall(text):
        if host.lower() not in ALLOWED:
            found.add("unapproved domain")
    for value in re.findall(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])", text):
        try:
            ipaddress.ip_address(value)
        except ValueError:
            continue
        found.add("IP address")
    if re.search(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", text):
        found.add("private key")
    return sorted(found)


def check(root=ROOT):
    failures = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        try:
            issues = reasons(path.read_text())
        except UnicodeError:
            issues = ["unexpected binary"]
        if issues:
            failures.append((str(path.relative_to(root)), issues))
    return failures


if __name__ == "__main__":
    failures = check()
    for path, issues in failures:
        print(f"{path}: {', '.join(issues)}", file=sys.stderr)
    if failures:
        raise SystemExit(1)
    print("Portable GitOps source guard passed")
