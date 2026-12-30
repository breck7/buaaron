#!/usr/bin/env python3
"""Check generated archive counts, search exports, and local page links across subfolders."""
import csv
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from folders import all_folders, folder_for_post

ROOT = Path(__file__).resolve().parent.parent


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links = []
        self.ids = set()
        self.h1 = self.main = self.rows = 0
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.h1 += tag == 'h1'
        self.main += tag == 'main' or attrs.get('role') == 'main'
        self.rows += 'post-row' in attrs.get('class', '').split()
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        for key in ('href', 'src'):
            if key in attrs:
                self.links.append(attrs[key])


posts = json.loads((ROOT / 'archive.json').read_text())
folders = all_folders(posts)
html_paths = list(ROOT.glob('*.html'))
for folder in folders:
    html_paths.extend((ROOT / folder).glob('*.html'))

files = {path.resolve(): Page(path.read_text(errors='replace')) for path in html_paths}
errors = []
for name in ('index.html', 'search.html'):
    if (ROOT / name).resolve() not in files:
        errors.append(f'Missing {name}; build first')

for path, page in files.items():
    rel = path.relative_to(ROOT.resolve())
    if page.h1 != 1 or page.main != 1:
        errors.append(f'{rel}: expected one heading and main region (h1={page.h1}, main={page.main})')
    for link in page.links:
        url = urlsplit(link)
        if url.scheme or url.netloc:
            continue
        target = (path.parent / unquote(url.path)).resolve() if url.path else path
        if not target.exists():
            errors.append(f'{rel}: missing {link}')
        elif url.fragment and target in files and unquote(url.fragment) not in files[target].ids:
            errors.append(f'{rel}: missing anchor {link}')

idx_path = (ROOT / 'index.html').resolve()
if idx_path in files and files[idx_path].rows != len(posts):
    errors.append(f'Archive row count ({files[idx_path].rows}) differs from archive.json ({len(posts)})')

rows = json.loads((ROOT / 'search.json').read_text())
if len(rows) != len(posts):
    errors.append(f'Search JSON row count ({len(rows)}) differs from archive.json ({len(posts)})')

with (ROOT / 'search.csv').open(newline='') as f:
    csv_rows = list(csv.DictReader(f))
if len(csv_rows) != len(posts):
    errors.append(f'Search CSV row count ({len(csv_rows)}) differs from archive.json ({len(posts)})')

for post in posts:
    folder = folder_for_post(post)
    for suffix in ('.scroll', '.html', '.txt'):
        if not (ROOT / folder / (post['slug'] + suffix)).exists():
            errors.append(f"Missing {folder}/{post['slug']}{suffix}")

if errors:
    raise SystemExit('\n'.join(errors[:50]))
print(f'{len(posts)} articles across {len(folders)} subfolders; {len(files)} pages; no issues.')
