#!/usr/bin/env python3
"""Document and reproduce fetching source pages from http://www.aaronsw.com/.

The initial archive crawl on 2026-12-29 fetched:
  1. http://www.aaronsw.com/robots.txt (respected for exclusions, e.g. /weblog/000081)
  2. http://www.aaronsw.com/weblog/fullarchive and /weblog/archive plus recursive
     prev/next and internal /weblog/<slug> discovery -> src/pages/<slug>.html and
     src/discovered.json
  3. http://www.aaronsw.com/weblog/about -> src/about.html
  4. http://www.aaronsw.com/2002/ Writing section (25 essays) and /2002/howto/
     (3 tutorials: cvs, passwords, stream) -> src/essays/

Run with --refresh to re-fetch from live aaronsw.com into originals/html/.
Without --refresh, this script verifies that the saved crawl directory is present.
"""
import argparse
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT.parent / 'src'
USER_AGENT = 'buaaron-archiver/1.0 (+https://buaaron.breck.lol/)'


def fetch_url(url, dest):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        dest.write_bytes(resp.read())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src', type=Path, default=DEFAULT_SRC, help='Crawl directory containing discovered.json, pages/, essays/, about.html')
    parser.add_argument('--refresh', action='store_true', help='Re-fetch all URLs currently listed in archive.json into originals/html/')
    parser.add_argument('--delay', type=float, default=0.15, help='Polite delay between HTTP requests when refreshing')
    args = parser.parse_args()

    if args.refresh:
        archive = json.loads((ROOT / 'archive.json').read_text())
        out_dir = ROOT / 'originals' / 'html'
        out_dir.mkdir(parents=True, exist_ok=True)
        for i, post in enumerate(archive, 1):
            dest = out_dir / f"{post['slug']}.html"
            fetch_url(post['url'], dest)
            if i % 50 == 0:
                print(f'Fetched {i}/{len(archive)}...')
            time.sleep(args.delay)
        print(f'Refreshed {len(archive)} source pages into {out_dir}.')
    else:
        required = [args.src / 'discovered.json', args.src / 'pages', args.src / 'essays', args.src / 'about.html']
        missing = [str(p) for p in required if not p.exists()]
        if missing:
            raise SystemExit('Missing crawl inputs: ' + ', '.join(missing))
        disc = json.loads((args.src / 'discovered.json').read_text())
        ok = sum(1 for v in disc.values() if str(v) == '200')
        print(f'Verified saved crawl at {args.src}: {ok} HTTP-200 weblog entries, {len(list((args.src / "essays").iterdir()))} essay files, about.html present.')


if __name__ == '__main__':
    main()
