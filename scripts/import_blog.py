#!/usr/bin/env python3
"""Build post sources from archive.json metadata and originals/<slug>.scroll bodies.

Writes posts into year/quarter subfolders (see scripts/folders.py) so Scroll builds
each subfolder independently without running out of memory. Supports dated posts
(ISO YYYY-MM-DD) and undated posts (undated: true, sentinel date 0000-01-01).
"""
import html
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from folders import folder_for_post

ROOT = Path(__file__).resolve().parent.parent
site = json.loads((ROOT / 'site.json').read_text())
site_name = site['name']
posts = json.loads((ROOT / 'archive.json').read_text())
reserved = {
    'bu', 'head', 'sub-header', 'sub-footer', 'readme', 'search', 'site',
    'style', 'footer', 'homeFooter', 'post-header', 'index', 'blog', 'favicon',
}

outputs = {}
for post in posts:
    slug = post['slug']
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug) or slug in reserved or slug in outputs:
        raise ValueError(f'Invalid, reserved, or duplicate slug: {slug}')
    for key in ('title', 'url'):
        if not isinstance(post.get(key), str) or not post[key].strip() or '\n' in post[key] or '\r' in post[key]:
            raise ValueError(f'{slug}: {key} must be a nonempty single line')
    undated = bool(post.get('undated'))
    if undated:
        date_lines = 'date 0000-01-01\nundated true'
    else:
        d = post.get('date', '')
        if not isinstance(d, str) or not d.strip() or '\n' in d or '\r' in d:
            raise ValueError(f'{slug}: date must be a nonempty single line')
        date.fromisoformat(d)
        date_lines = f'date {d}'
    if urlparse(post['url']).scheme not in ('http', 'https') or not urlparse(post['url']).netloc:
        raise ValueError(f'{slug}: invalid original URL')
    body = (ROOT / 'originals' / (slug + '.scroll')).read_text().strip()
    if not body:
        raise ValueError(f'{slug}: empty body')
    # Rewrite relative image paths for one-level-deep subfolders
    body = re.sub(r'^image assets/', 'image ../assets/', body, flags=re.M)
    title = html.escape(post['title'], quote=True)
    url = html.escape(post['url'], quote=True)
    folder = folder_for_post(post)
    edit_base = f'https://github.com/breck7/{site_name}/blob/main/{folder}/'
    outputs[slug] = (
        folder,
        f"title {title}\n{date_lines}\ncanonicalUrl {url}\neditBaseUrl {edit_base}\n\n"
        f"../sub-header.scroll\n\n{body}\n\n../sub-footer.scroll\n",
    )

# Clean up any legacy root-level post files before writing subfolder posts
removed_root = 0
for slug in outputs:
    for ext in ('.scroll', '.html', '.txt'):
        legacy = ROOT / f'{slug}{ext}'
        if legacy.exists():
            legacy.unlink()
            removed_root += 1

folders_used = set()
for slug, (folder, text) in outputs.items():
    dest_dir = ROOT / folder
    dest_dir.mkdir(exist_ok=True)
    folders_used.add(folder)
    (dest_dir / f'{slug}.scroll').write_text(text)

print(f'Imported {len(outputs)} articles into {len(folders_used)} subfolders (removed {removed_root} legacy root files).')
