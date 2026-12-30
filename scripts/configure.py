#!/usr/bin/env python3
"""Generate site identity and index files from site.json."""
import html
import json
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent


def configure(root=ROOT):
    config = json.loads((root / 'site.json').read_text())
    for key in ('name', 'author', 'originalUrl', 'baseUrl'):
        if not isinstance(config.get(key), str) or '\n' in config[key] or '\r' in config[key]:
            raise ValueError(f'{key} must be a single-line string')
    for key in ('originalUrl', 'baseUrl'):
        value = config[key]
        if value and (urlparse(value).scheme not in ('https', 'http') or not urlparse(value).netloc):
            raise ValueError(f'{key} must be an absolute HTTP(S) URL')
    if not config['name'].strip() or not config['author'].strip() or not config['originalUrl']:
        raise ValueError('name, author, and originalUrl are required')
    name, author, original, base = (html.escape(config[k], quote=True) for k in ('name', 'author', 'originalUrl', 'baseUrl'))
    description = f'boo {author}. made by @breckyunits'
    base_line = f'baseUrl {base}\n' if base else ''

    (root / 'head.scroll').write_text(f'''importOnly
{base_line}openGraphImage og.png
blog.parsers
editBaseUrl https://github.com/breck7/{name}/blob/main/
bu.scroll
replace BU_SITE_NAME {name}
replace BU_SITE_DESCRIPTION {description}
originalBlogUrl {original}
replace BU_ORIGINAL_LABEL Original blog ↗
replace BU_POST_DATE postDate

replace BU_AARON_FOOTER
 viewSource
 footer
  addClass site-footer
  span BU_SITE_NAME
  BU_SITE_DESCRIPTION
   https://twitter.com/breckyunits @breckyunits
  Writing by Aaron Swartz, from aaronsw.com, licensed CC BY-NC-SA
   link http://www.aaronsw.com/ aaronsw.com
   link https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode CC BY-NC-SA
  BU_ORIGINAL_LABEL
   originalLink
  git clone https://github.com/breck7/BU_SITE_NAME
   linkify false
   addClass clone-command

BU_HEAD
''')

    (root / 'sub-header.scroll').write_text(f'''importOnly
{base_line}openGraphImage og.png
blog.parsers
bu.scroll
replace BU_SITE_NAME {name}
replace BU_SITE_DESCRIPTION {description}
originalBlogUrl {original}
replace BU_ORIGINAL_LABEL Original blog ↗
replace BU_POST_DATE postDate

replace BU_AARON_FOOTER
 viewSource
 footer
  addClass site-footer
  span BU_SITE_NAME
  BU_SITE_DESCRIPTION
   https://twitter.com/breckyunits @breckyunits
  Writing by Aaron Swartz, from aaronsw.com, licensed CC BY-NC-SA
   link http://www.aaronsw.com/ aaronsw.com
   link https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode CC BY-NC-SA
  BU_ORIGINAL_LABEL
   originalLink
  git clone https://github.com/breck7/BU_SITE_NAME
   linkify false
   addClass clone-command

inlineMarkups
 *
 _
 `
metaTags
favicon ../favicon.svg
../style.css

a Skip to content
 href #main
 addClass skip-link

header
 addClass site-header
 div
  addClass site-identity
  BU_SITE_NAME
   ../index.html
   addClass wordmark
  BU_SITE_DESCRIPTION
   https://twitter.com/breckyunits @breckyunits
   addClass site-description
  git clone https://github.com/breck7/BU_SITE_NAME
   linkify false
   addClass clone-command
 nav
  aria-label Main navigation
  Search
   ../search.html
  BU_ORIGINAL_LABEL
   originalLink

container 720px
 addClass article-header
a ← All writing
 href ../index.html#archive-heading
 addClass back
BU_POST_DATE
printTitle
clearStack

container 720px
 id main
 role main
 addClass prose
''')

    (root / 'sub-footer.scroll').write_text('''importOnly
tags Posts
buildHtml
buildTxt

clearStack
keyboardNav
printFormatLinks
homeFooter.scroll
''')

    readme = root / 'readme.scroll'
    opening_comments = []
    if readme.exists():
        for line in readme.read_text().splitlines(keepends=True):
            if line.startswith('//') or line.startswith(' ') or not line.strip():
                opening_comments.append(line)
            else:
                break
    readme.write_text(''.join(opening_comments) + f'''title {name} — Archive
description {description}
permalink index.html
canonicalUrl {original}
buildHtml
head.scroll

container 1120px
 id main
 role main
 addClass archive

# All posts
 id archive-heading

BU_ARCHIVE
clearStack
homeFooter.scroll
site.js
''')

    (root / 'search.scroll').write_text(f'''title Search — {name}
description Search the full text of {author}'s writing.
permalink search.html
canonicalUrl search.html
buildHtml
buildJson
buildCsv
head.scroll

container 1120px
 tag main
 id main
 addClass search-page

h1 Search all writing
Search the full text of all posts.
archivePosts Posts
 select title titleLink date text
  printTable

tableSearch
clearStack
homeFooter.scroll
''')


if __name__ == '__main__':
    configure()
