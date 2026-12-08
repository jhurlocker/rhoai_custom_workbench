# Validation record — 2026-12-07

Both recipes completed the host-Podman build/test/push/register flow. No
in-cluster build jobs, custom SCCs, or runner were used. GitLab and the retired
runner stack were removed after their exact deletion lists were approved.

| Recipe | Wheelhouse build | Internal-index build | Random UID / group 0 | README and web startup | Added-layer audit |
|---|---|---|---|---|---|
| datascience-maas | network=none, passed | loopback wheel mirror, passed | offline 39026; index 40033 | empty home seeded, user copy preserved; 8888/NB_PREFIX passed | 131 added files; zero findings |
| codeserver-kiro | network=none, passed | loopback wheel mirror, passed | offline 37326; index 55745 | empty home seeded, user copy preserved; 8888/NB_PREFIX passed | 29 added files; zero findings |

Final registered public images:

- `quay.io/jhurlocker/datascience-maas@sha256:32fc03d2cd4d608fe52dd202e5765ea4484d43d833da2c864e82e846be73a62b`
- `quay.io/jhurlocker/codeserver-kiro@sha256:30368e1351c6cdbaecd3ebf22cb25a18c4f8e914cbbc3d3c15ffbf04d0c74a35`

Each public digest was pulled anonymously and its config ID matched the tested
local image. The pulled images passed package imports (and Kiro --version) as
UID 34567/group 0 with networking disabled. Both RHOAI ImageStreams imported the
exact digest and have the requested notebook-image/dashboard labels and tag
metadata. No Quay pull Secret or global pull-secret modification was needed.

Kiro 3.9.0 uses the official versioned x86_64 Linux glibc archive; the recipe pins
SHA-256 `acb691e5e7eef5ee34b8bdd1de115d88e1db66e3d5d0ecdb61dd8de63c7f91f6`.
Prepare verifies the archive and version. Build extracts it offline; no sign-in
was attempted. Binary help confirms `kiro-cli login --use-device-flow`.

Sensitive-data checks passed for every published variant: image configuration,
build history and all added layers, common credential-file paths, internal
cluster hostname checks, and exact comparison against host Quay credential bytes
in memory. No matched credentials, keys or internal cluster hostnames were found.
No credentials were included in build contexts/bundles or printed in reports.
The shipped vendor bases and official Kiro binary are trusted inputs; this is
not a complete upstream-source security or vulnerability audit.

The two bundle tarballs passed their outer SHA-256 checks; each build verifies
the full internal manifest. Seven metadata/integrity/configuration tests,
Python/YAML/Bash syntax checks, preflight and git diff checks passed. A deliberate
failed import test verified that temporary containers/volumes are cleaned and
an old passing test receipt is invalidated.

Connected index validation used a temporary loopback-only PEP 503 mirror of the
prepared wheels, with host networking only for that fixture. It has been stopped.
The actual offline requirement was validated with `podman build --network=none`
and `pip --no-index --find-links`. A fully disconnected cluster and base-image
mirror were not available and are not claimed as tested. Kiro's hosted runtime
still requires outbound HTTPS to AWS.

Detailed sanitized receipts and logs remain in the local, gitignored
progress/evidence/script-first directory.
