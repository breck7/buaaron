#!/usr/bin/env python3
"""Subfolder layout for buaaron posts.

Splits 2002 by quarter (2002-q1..2002-q4), keeps 2003..2012 one folder per year,
and places undated essays in undated/. Every folder has <= 172 posts so Scroll
builds each folder quickly with low memory.
"""


def folder_for_post(post):
    if post.get('undated') or not post.get('date'):
        return 'undated'
    d = post['date']
    year = d[:4]
    if year == '2002':
        month = int(d[5:7])
        q = (month - 1) // 3 + 1
        return f'2002-q{q}'
    return year


def all_folders(posts):
    seen = []
    seen_set = set()
    for post in posts:
        f = folder_for_post(post)
        if f not in seen_set:
            seen_set.add(f)
            seen.append(f)
    return sorted(seen, key=lambda name: (name == 'undated', name))
