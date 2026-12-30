#!/usr/bin/env python3
"""Run scroll test per subfolder + root, then scripts/verify.py."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from folders import all_folders

ROOT = Path(__file__).resolve().parent.parent


def find_scroll():
    env_bin = os.environ.get('SCROLL_BIN')
    if env_bin and Path(env_bin).exists():
        return env_bin
    local = ROOT / 'node_modules' / '.bin' / 'scroll'
    if local.exists():
        return str(local)
    which = shutil.which('scroll')
    if which:
        return which
    raise FileNotFoundError('Could not find scroll CLI on PATH or in SCROLL_BIN')


def main():
    t0 = time.monotonic()
    scroll_bin = find_scroll()
    posts = json.loads((ROOT / 'archive.json').read_text())
    folders = all_folders(posts)

    for label, cwd in [(f + '/', ROOT / f) for f in folders] + [('root', ROOT)]:
        res = subprocess.run([scroll_bin, 'test'], cwd=cwd, capture_output=True, text=True)
        if res.returncode != 0:
            sys.stderr.write(f'scroll test failed in {label}:\n{res.stdout}{res.stderr}')
            raise SystemExit(res.returncode)
        summary = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
        print(f'scroll test {label}: {summary[-1] if summary else "ok"}')

    vres = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'verify.py')], cwd=ROOT)
    if vres.returncode != 0:
        raise SystemExit(vres.returncode)
    print(f'All checks passed in {time.monotonic() - t0:.2f}s.')


if __name__ == '__main__':
    main()
