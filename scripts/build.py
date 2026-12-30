#!/usr/bin/env python3
"""Build buaaron in batches: configure, build each post subfolder, then build root."""
import html
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from configure import configure
from folders import all_folders, folder_for_post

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


def run_scroll(scroll_bin, cwd, *args):
    t0 = time.monotonic()
    res = subprocess.run([scroll_bin, *args], cwd=cwd, capture_output=True, text=True)
    dt = time.monotonic() - t0
    if res.returncode != 0:
        sys.stderr.write(res.stdout)
        sys.stderr.write(res.stderr)
        raise SystemExit(f'scroll {" ".join(args)} failed in {cwd} (exit {res.returncode})')
    return dt, res.stdout


def write_root_indices(posts):
    index_rows = []
    search_rows = []
    for post in posts:
        slug = post['slug']
        folder = folder_for_post(post)
        permalink = f'{folder}/{slug}.html'
        txt_path = ROOT / folder / f'{slug}.txt'
        raw_txt = txt_path.read_text(errors='replace') if txt_path.exists() else ''
        words = len(re.findall(r'\S+', raw_txt))
        minutes = round(max(0.1, words / 200.0), 1)
        undated = bool(post.get('undated')) or not post.get('date')
        d = '' if undated else post['date']
        year = 0 if undated else int(d[:4])
        search_date = '' if undated else datetime.strptime(d, '%Y-%m-%d').strftime('%m/%d/%Y')
        collapsed_txt = re.sub(r'\s+', ' ', raw_txt).strip()
        # Escape title for Scroll particle concatenation in printArchive
        safe_title = html.escape(post['title'], quote=True)
        index_rows.append({
            'permalink': permalink,
            'title': safe_title,
            'date': d,
            'year': year,
            'undated': undated,
            'minutes': minutes,
        })
        search_rows.append({
            'title': post['title'],
            'titleLink': permalink,
            'date': search_date,
            'text': collapsed_txt,
        })

    # Order archive newest-first, undated at the end
    index_rows.sort(key=lambda r: (r['undated'], '' if r['undated'] else r['date'], r['permalink']), reverse=False)
    dated_rows = [r for r in index_rows if not r['undated']]
    undated_rows = [r for r in index_rows if r['undated']]
    dated_rows.sort(key=lambda r: (r['date'], r['permalink']), reverse=True)
    ordered_index = dated_rows + undated_rows

    # Order search newest-first to match archive
    search_map = {r['titleLink']: r for r in search_rows}
    ordered_search = [search_map[r['permalink']] for r in ordered_index]

    (ROOT / '.archive-index.json').write_text(json.dumps(ordered_index, ensure_ascii=False))
    (ROOT / '.archive-search.json').write_text(json.dumps(ordered_search, ensure_ascii=False))


def main():
    t_total = time.monotonic()
    configure(ROOT)
    scroll_bin = find_scroll()
    posts = json.loads((ROOT / 'archive.json').read_text())
    folders = all_folders(posts)

    for folder in folders:
        folder_path = ROOT / folder
        if not folder_path.is_dir():
            raise SystemExit(f'Missing subfolder {folder}; run npm run import first.')
        count = sum(1 for _ in folder_path.glob('*.scroll'))
        dt, _ = run_scroll(scroll_bin, folder_path, 'build')
        print(f'Built {folder}/ ({count} posts) in {dt:.2f}s')

    write_root_indices(posts)
    dt_root, _ = run_scroll(scroll_bin, ROOT, 'build')
    print(f'Built root (index, search, style, site) in {dt_root:.2f}s')

    total = time.monotonic() - t_total
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    # macOS returns bytes, Linux returns kilobytes
    peak_mb = ru.ru_maxrss / (1024 * 1024) if sys.platform == 'darwin' else ru.ru_maxrss / 1024
    print(f'Done: {len(posts)} posts across {len(folders)} subfolders + root in {total:.2f}s (peak child RSS ~{peak_mb:.0f} MB).')


if __name__ == '__main__':
    main()
