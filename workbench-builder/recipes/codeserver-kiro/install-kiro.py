#!/usr/bin/env python3
"""Extract just the official executable offline, without trusting zip paths."""
import os
from pathlib import Path
import sys
import zipfile

archive, destination = sys.argv[1:]
with zipfile.ZipFile(archive) as z:
    names = [n for n in z.namelist() if n == 'kiro-cli' or n.endswith('/kiro-cli')]
    names.sort(key=lambda n: ('/bin/' not in n, len(n)))
    if not names:
        raise SystemExit('Kiro archive has no kiro-cli executable')
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=True)
    executable = root / 'kiro-cli'
    executable.write_bytes(z.read(names[0]))
    executable.chmod(0o775)
    os.chown(executable, -1, 0)
