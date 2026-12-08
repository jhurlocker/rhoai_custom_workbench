#!/usr/bin/env python3
"""Validate tenant inputs before committing an onboarding change (requires PyYAML)."""
import pathlib
import re
import sys

import yaml


def validate(tenant):
    if not isinstance(tenant, dict) or set(tenant) != {"user", "project", "displayName", "workbench"}:
        raise ValueError("expected user, project, displayName and workbench only")
    user = tenant["user"]
    if not isinstance(user, str) or not user.strip() or len(user) > 128 or any(ord(c) < 32 for c in user):
        raise ValueError("invalid user")
    if not isinstance(tenant["displayName"], str) or not 1 <= len(tenant["displayName"]) <= 128:
        raise ValueError("invalid displayName")
    project = tenant["project"]
    if not isinstance(project, str) or len(project) > 63 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", project):
        raise ValueError("invalid project")
    if project.startswith(("openshift", "kube-")) or project in ("default", "maas-gitops"):
        raise ValueError("reserved project")
    w = tenant["workbench"]
    if not isinstance(w, dict) or set(w) != {"name", "imageStreamTag", "image", "size", "storage"}:
        raise ValueError("invalid workbench fields")
    if not isinstance(w["name"], str) or len(w["name"]) > 50 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", w["name"]):
        raise ValueError("invalid workbench name")
    if w["size"] not in ("small", "medium", "large"):
        raise ValueError("size must be small, medium or large")
    if not isinstance(w["storage"], str) or not re.fullmatch(r"[1-9][0-9]*(?:Gi|Ti)", w["storage"]):
        raise ValueError("invalid storage quantity")
    if not isinstance(w["imageStreamTag"], str) or not re.fullmatch(r"[a-z0-9-]+:[A-Za-z0-9_.-]+", w["imageStreamTag"]):
        raise ValueError("invalid imageStreamTag")
    if not isinstance(w["image"], str) or not re.fullmatch(r"[a-z0-9./:_-]+@sha256:[a-f0-9]{64}", w["image"]):
        raise ValueError("image must be digest-pinned")


def main(paths):
    seen = set()
    for path in paths:
        try:
            tenant = yaml.safe_load(pathlib.Path(path).read_text())
            validate(tenant)
            if tenant["project"] in seen:
                raise ValueError("duplicate project")
            seen.add(tenant["project"])
        except (ValueError, TypeError, KeyError, OSError, yaml.YAMLError) as exc:
            # Do not echo tenant contents or parser excerpts into CI logs.
            reason = str(exc) if type(exc) is ValueError else type(exc).__name__
            print(f"{path}: {reason}", file=sys.stderr)
            return 1
    print(f"Validated {len(seen)} tenant(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
