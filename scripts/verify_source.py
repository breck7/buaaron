#!/usr/bin/env python3
"""Check rendered source words and reference links after conversion and build.

Compares each saved source page in originals/html/<slug>.html against the built
<slug>.html (#main). Reports any missing source words or dropped links.
"""
import collections
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from folders import folder_for_post

ROOT = Path(__file__).resolve().parent.parent


def strip_source(raw, kind):
    if kind == 'raw':
        return BeautifulSoup(f'<div><p>{raw}</p></div>', 'lxml').div
    soup = BeautifulSoup(raw, 'lxml')
    if kind in ('weblog_a', 'weblog_b'):
        content = soup.find('div', class_='content') or soup.body
        if kind == 'weblog_b':
            h1 = content.find('h1')
            if h1:
                h1.decompose()
        posted = content.find('p', class_='posted')
        if posted:
            for sib in list(posted.find_next_siblings()):
                sib.decompose()
            posted.decompose()
        for sel in ['#comments_body', '#comments', '#comments_show', '.comments-head', '.comments-body', '.menu', 'form', 'script', 'style', 'address', '.footertag']:
            for el in content.select(sel):
                el.decompose()
        return content
    else:
        for el in soup.select('script, style, #head, .footertag, form'):
            el.decompose()
        content = soup.find('div', class_='content') or soup.body
        h1 = content.find('h1')
        if h1:
            h1.decompose()
        for child in list(content.children)[:4]:
            if getattr(child, 'name', None) in ('p', 'a') and child.get_text(strip=True) == 'Aaron Swartz':
                child.decompose()
        return content


def words(node):
    for br in node.select('br'):
        br.replace_with(' ')
    for block in node.select('p,li,h1,h2,h3,h4,h5,h6,div,blockquote,pre,td,th,dt,dd'):
        block.insert_before(' ')
        block.insert_after(' ')
    return collections.Counter(w for w in re.findall(r'[a-z]+', node.get_text().lower()) if len(w) > 1)


def main():
    pages = {p['slug']: p for p in json.loads((ROOT / 'originals' / 'pages.json').read_text())}
    archive = json.loads((ROOT / 'archive.json').read_text())
    word_issues = []
    link_issues = []
    for post in archive:
        slug = post['slug']
        raw = (ROOT / 'originals' / 'html' / f'{slug}.html').read_text(errors='replace')
        src = strip_source(raw, pages[slug]['kind'])
        folder = folder_for_post(post)
        out_soup = BeautifulSoup((ROOT / folder / f'{slug}.html').read_text(errors='replace'), 'lxml')
        main_el = out_soup.select_one('#main')
        if main_el is None:
            word_issues.append(f'{slug}: missing #main')
            continue
        missing_w = words(src) - words(main_el)
        if sum(missing_w.values()) > 5:
            top = dict(missing_w.most_common(8))
            word_issues.append(f'{slug}: missing {sum(missing_w.values())} words {top}')
        out_links = {a['href'] for a in main_el.select('a[href]')}
        for a in src.select('a[href]'):
            href = (a.get('href') or '').strip()
            if not href or href.startswith(('#', 'javascript:', 'data:')):
                continue
            if 'whowriteswikipedia_fn' in href:
                continue
            full = re.sub(r'\s+', '', urljoin(post['url'], href))
            if urlparse(full).scheme not in ('http', 'https', 'mailto'):
                continue
            if a.get_text(strip=True) and full not in out_links:
                link_issues.append(f'{slug}: missing link {full}')

    print(f'Checked {len(archive)} pages: {len(word_issues)} word issues (>5 words), {len(link_issues)} missing links.')
    for msg in word_issues[:20]:
        print('  WORD:', msg)
    for msg in link_issues[:20]:
        print('  LINK:', msg)
    if word_issues:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
