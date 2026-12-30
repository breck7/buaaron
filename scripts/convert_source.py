#!/usr/bin/env python3
"""Convert saved aaronsw.com source HTML into native Scroll bodies, assets, and archive.json.

Reads from ../src/ (discovered.json, pages/, essays/, about.html, robots.txt, probe_num.json):
  - 1,287 weblog posts (both MovableType #banner layout and Raw Thought layout)
  - whowriteswikipedia_fn1 and whowriteswikipedia_fn2 folded into whowriteswikipedia
  - 001600 kept as-is ("Not so fast, spez.") with its neighboring nav title
  - /weblog/about ("What is going on here?")
  - 25 /2002/ Writing essays and 3 /2002/howto/ tutorials

Strips comments, comment forms, and site chrome. Preserves code blocks, ordered/unordered
and nested lists, footnotes, blockquotes, links, and images. Downloads reachable article
images into assets/ and records image accounting in originals/images.json.
"""
import concurrent.futures
import hashlib
import html
import json
import mimetypes
import re
import shutil
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Comment, NavigableString

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent / 'src'
ASSETS = ROOT / 'assets'
ORIGINALS = ROOT / 'originals'
HTML_BACKUP = ORIGINALS / 'html'

SCROLL_CUES = set(["!","#","##","###","####","#####","${cue}","*","***","****","-","---","//",">","?","[]","[x]","a","abstractAssertion","abstractBuildCommand","abstractCaptioned","abstractConstant","abstractIconButton","abstractMacro","abstractMarkupParameter","abstractMeasure","abstractParseRule","abstractPlot","abstractPlotLabel","abstractPosts","abstractPrintMeta","abstractScrollWithRequirements","abstractTextLink","abstractTopLevelSingleMeta","abstractUrlSetting","abstractValidationRule","accept","action","addClass","alt","archivePosts","aria-label","article","aside","assertRowCount","assertSilenceBelowErrors","atomParser","atoms","autocomplete","autoplay","background","barchart","baseParser","belowAsCode","belowAsHtml","blink","blockquote","bold","boolean","br","buildConcepts","buildMeasures","button","canvas","caption","catchAllAtomDelimiter","catchAllAtomType","catchAllParser","center","chat","checked","class","classicForm","clearStack","click","cloc","closeSubparticles","code","codeFromFile","codeWithHeader","color","colspan","comment","compiler","compose","compute","conceptTemplate","concepts","container","content","contentKey","counter","css","cue","dashboard","data","datatable","date","dateline","dayjs","debugParsers","debugSourceMap","debugSourceStack","delimiter","dependencies","description","dinkus","disabled","disk","div","dumpConcept","em","email","enctype","endColumns","endSnippet","enum","enumFromAtomTypes","eval","evalJs","example","examples","expander","extends","favicon","fetch","fileNav","fill","float","font","footer","footnoteDefinition","for","form","groupBy","h1","h2","h3","h4","header","heatrix","heatrixAdvanced","height","hidden","hoverNote","href","html","id","iframe","iframes","image","img","import","importOnly","imported","impute","inScope","indentCharacter","inlineCss","inlineJs","inlineMarkup","inlineMarkups","inlineMarkupsOn","input","int","iris","italics","javascript","joinSubparticlesWith","jsonScript","kbd","keyboardNav","keywords","label","leftRightButtons","li","limit","linechart","link","linkTitle","linkify","links","listDelimiter","loadConcepts","loop","loremIpsum","main","map","max","maxlength","meta","metaTags","method","min","modal","moveToFooter","multiple","music","name","nav","noFormat","noSnippet","notices","ol","onclick","onsubmit","openGraph","openSubparticles","option","orderBy","originalBlogUrl","originalLink","p","paint","parseDate","path","pattern","placeholder","plainText","popMacros","popularity","postDate","posts","postsMeta","pre","printArchive","printColumn","printFullSnippets","printRelated","printScrollLeetSheet","printShortSnippets","printSnippets","printTable","printTitle","printUsageStats","prism","prismFromFile","quote","radius","range","rank","readonly","redirectTo","reduce","regex","rel","rename","required","reservedAtoms","reverse","right","role","rows","rowspan","run","runNodejs","sampleData","scatterplot","script","scrollButton","scrollForm","scrollLink","scrollNav","scrollParagraph","scrollParseDate","scrollVideo","section","select","selected","shuffle","single","sort","span","splitDay","splitDayName","splitDayOfMonth","splitMonth","splitMonthName","splitYear","src","stamp","step","stopwatch","strike","string","stringTemplate","stroke","strong","style","styles","subparticlesKey","summarize","symbol","tabindex","table","tag","tags","target","tbody","td","textarea","th","thanksTo","thead","theme","thinColumns","title","toStamp","tr","transpose","type","ul","undated","underline","unselect","useParserPool","value","video","viewSource","where","width","x","y","y="])
# Additional common Scroll/HTML cues to always guard with "* " when starting a paragraph
SCROLL_CUES.update({
    'p', 'a', 'div', 'span', 'section', 'article', 'header', 'footer', 'nav', 'main',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li', 'hr', 'br', 'pre', 'code',
    'quote', 'blockquote', 'image', 'img', 'table', 'tr', 'td', 'th', 'form', 'input',
    'button', 'label', 'select', 'script', 'style', 'meta', 'link', 'title', 'date',
    'author', 'tags', 'permalink', 'canonicalUrl', 'baseUrl', 'import', 'importOnly',
    'replace', 'comment', 'container', 'clearStack', 'buildHtml', 'buildTxt', 'buildJson',
    'buildCsv', 'printTitle', 'printDate', 'postDate', 'undated', 'homeFooter', 'footer',
    'head', 'bu', 'site', 'search', 'posts', 'postsMeta', 'archivePosts', 'viewSource',
    'originalLink', 'originalBlogUrl', 'keyboardNav', 'printFormatLinks', 'tableSearch',
    'inlineMarkups', 'metaTags', 'favicon', 'openGraphImage', 'editBaseUrl', 'css', 'html',
    'csv', 'tsv', 'json', 'yaml', 'xml', 'sql', 'bash', 'sh', 'python', 'javascript',
    'center', 'left', 'right', 'columns', 'column', 'note', 'footnote', 'caption', 'id',
    'href', 'class', 'addClass', 'bold', 'italics', 'underline', 'strike', 'linkify',
    'dateline', 'katex', 'math', 'svg', 'iframe', 'video', 'audio', 'embed', 'object',
})

MONTHS = {
    'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
    'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
}

USER_AGENT = 'Mozilla/5.0 (compatible; buaaron-archiver/1.0; +https://buaaron.breck.lol/)'


def clean(text):
    text = text.replace('\u2028', ' ').replace('\u2029', ' ').replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', text).strip()


def esc(text):
    # Escape < and & for Scroll HTML safety, keep quotes natural
    return html.escape(text, quote=False)


def needs_para_prefix(text):
    if not text:
        return False
    first = text.split(' ', 1)[0]
    if first in SCROLL_CUES:
        return True
    if text.startswith(('#', '-', '*', '>', '//', '---', '===')):
        return True
    if re.match(r'^\d+\.\s', text):
        return True
    # Also guard lines ending in .scroll or .parsers or .css or .js
    if len(text.split()) == 1 and re.search(r'\.(scroll|parsers|css|js)$', text):
        return True
    return False


def safe_para_prefix(text, prefix=''):
    if prefix:
        return prefix + text
    if needs_para_prefix(text):
        return '* ' + text
    return text


def parse_date_str(raw_html):
    # 1. RDF dc:date
    m = re.search(r'<dc:date>(\d{4}-\d{2}-\d{2})', raw_html)
    if m:
        return m.group(1)
    # 2. <p class="posted">
    pm = re.search(r'<p\s+class=["\']posted["\'][^>]*>(.*?)</p>', raw_html, re.I | re.S)
    if pm:
        dtext = re.sub(r'<[^>]+>', ' ', pm.group(1))
        # ISO date YYYY-MM-DD
        im = re.search(r'(\d{4}-\d{2}-\d{2})', dtext)
        if im:
            return im.group(1)
        # Month D, YYYY
        mm = re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s+(\d{4})', dtext, re.I)
        if mm:
            month = MONTHS[mm.group(1).lower()]
            return f'{int(mm.group(3)):04d}-{month:02d}-{int(mm.group(2)):02d}'
    return ''


def kebab_slug(name):
    name = re.sub(r'\.html$', '', name)
    # Split camelCase
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1-\2', name)
    s = re.sub(r'[^a-zA-Z0-9]+', '-', s).strip('-').lower()
    return s


def style_of(tag):
    if tag.name in ('b', 'strong'):
        return 'bold'
    if tag.name in ('i', 'em', 'cite'):
        return 'italics'
    if tag.name == 'span':
        style = (tag.get('style') or '').replace(' ', '').lower()
        if 'font-weight:bold' in style:
            return 'bold'
        if 'font-style:italic' in style:
            return 'italics'
    return None


def safe_href(raw_href, base_url, slug_map=None, local_anchors=None):
    href = (raw_href or '').strip()
    if not href or href.startswith(('javascript:', 'data:')):
        return None
    if href.startswith('#'):
        frag = href[1:]
        if local_anchors is not None and frag not in local_anchors:
            return None
        return href
    # Special footnote folding for whowriteswikipedia
    if 'whowriteswikipedia_fn1' in href:
        return '#fn1'
    if 'whowriteswikipedia_fn2' in href:
        return '#fn2'
    resolved = urljoin(base_url, href)
    parsed = urlparse(resolved)
    if parsed.scheme in ('http', 'https', 'mailto'):
        # Strip whitespace/newlines from URLs
        resolved = re.sub(r'\s+', '', resolved)
        return resolved
    return None


def inline_lines(node, base_url, indent='', prefix='', local_anchors=None, elem_id=None):
    text = clean(node.get_text())
    if not text:
        return []
    # Escape & and < in text
    escaped_text = esc(text)
    line0 = indent + safe_para_prefix(escaped_text, prefix)
    child_indent = indent + ' '
    lines = [line0, child_indent + 'linkify false']
    if elem_id:
        safe_id = re.sub(r'[^a-zA-Z0-9_:-]', '', elem_id)
        if safe_id:
            lines.append(child_indent + 'id ' + safe_id)

    # Track occupied character spans to prevent overlapping Scroll aftertext directives
    used_ranges = []

    def claim(label):
        esc_label = esc(label)
        if not esc_label or '\n' in esc_label:
            return None
        # Find first occurrence in escaped_text not overlapping used_ranges
        start = 0
        while True:
            idx = escaped_text.find(esc_label, start)
            if idx == -1:
                return None
            end = idx + len(esc_label)
            if not any(not (end <= a or idx >= b) for a, b in used_ranges):
                used_ranges.append((idx, end))
                return esc_label
            start = idx + 1

    # Links first (higher priority than bold/italics)
    for a in node.find_all('a'):
        href = safe_href(a.get('href'), base_url, local_anchors=local_anchors)
        if not href:
            continue
        label = clean(a.get_text())
        if not label:
            continue
        claimed = claim(label)
        if claimed:
            lines.append(f'{child_indent}link {html.escape(href, quote=True)} {claimed}')

    # Bold / italics
    for tag in node.find_all(['b', 'strong', 'i', 'em', 'cite', 'span']):
        kind = style_of(tag)
        if not kind:
            continue
        if tag.find('a') or tag.find_parent('a'):
            continue
        label = clean(tag.get_text())
        if not label or len(label) < 2:
            continue
        claimed = claim(label)
        if claimed:
            lines.append(f'{child_indent}{kind} {claimed}')

    return lines


def image_block(img, base_url, image_map):
    raw_src = (img.get('src') or '').strip()
    if not raw_src:
        return []
    full_url = urljoin(base_url, raw_src)
    alt = clean(img.get('alt') or '')
    filename_like = bool(re.fullmatch(r'\S+\.(?:jpe?g|png|gif|webp|svg)', alt, re.I))
    caption = alt if (alt and not filename_like and len(alt) < 300) else ''
    info = image_map.get(full_url)
    if info and info.get('local'):
        lines = ['image ' + info['local']]
        if caption:
            lines.append(' caption ' + esc(caption))
        return ['\n'.join(lines)]
    # Not archived
    note = f'[Image not archived: {caption}]' if caption else '[Image not archived]'
    return [esc(note) + '\n linkify false']


def code_block(node, indent=''):
    raw = node.get_text()
    raw = raw.replace('\r\n', '\n').replace('\r', '\n')
    raw_lines = raw.split('\n')
    while raw_lines and not raw_lines[0].strip():
        raw_lines.pop(0)
    while raw_lines and not raw_lines[-1].strip():
        raw_lines.pop()
    if not raw_lines:
        return []
    out = [indent + 'code']
    for ln in raw_lines:
        # Keep non-empty indent so blank lines don't terminate the Scroll code tree
        out.append(indent + ' ' + ln)
    return ['\n'.join(out)]


def list_blocks(list_node, base_url, image_map, local_anchors, depth=0):
    indent = ' ' * depth
    is_ordered = list_node.name == 'ol'
    lines = []
    idx = 0
    for li in list_node.find_all('li', recursive=False):
        idx += 1
        prefix = f'{idx}. ' if is_ordered else '- '
        # Separate direct nested lists from item text
        nested_lists = []
        item_clone = BeautifulSoup('<div></div>', 'lxml').div
        for child in list(li.children):
            if isinstance(child, Comment):
                continue
            if getattr(child, 'name', None) in ('ul', 'ol'):
                nested_lists.append(child)
            else:
                item_clone.append(BeautifulSoup(str(child), 'lxml').body.contents[0] if getattr(child, 'name', None) else NavigableString(str(child)))
        li_id = li.get('id')
        item_lines = inline_lines(item_clone, base_url, indent=indent, prefix=prefix, local_anchors=local_anchors, elem_id=li_id)
        if item_lines:
            lines.extend(item_lines)
        elif nested_lists:
            lines.append(indent + prefix + '...')
        for nl in nested_lists:
            sub = list_blocks(nl, base_url, image_map, local_anchors, depth + 1)
            lines.extend(sub)
    return lines


def paragraph_blocks(node, base_url, image_map, local_anchors, indent='', prefix=''):
    blocks = []
    segment = []
    elem_id = node.get('id') if hasattr(node, 'get') else None

    def flush(use_id=False):
        if not segment:
            return
        wrapper = BeautifulSoup('<div></div>', 'lxml').div
        for part in segment:
            wrapper.append(part)
        lines = inline_lines(wrapper, base_url, indent=indent, prefix=prefix, local_anchors=local_anchors, elem_id=elem_id if use_id else None)
        if lines:
            blocks.append('\n'.join(lines))
        segment.clear()

    first_flush = True
    for child in list(node.children):
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            segment.append(NavigableString(str(child)))
            continue
        if child.name == 'img':
            flush(first_flush); first_flush = False
            blocks.extend(image_block(child, base_url, image_map))
        elif child.name == 'a' and child.find('img') and not clean(child.get_text()):
            flush(first_flush); first_flush = False
            for im in child.find_all('img'):
                blocks.extend(image_block(im, base_url, image_map))
        elif child.name == 'br':
            flush(first_flush); first_flush = False
        elif child.name in ('script', 'style', 'form', 'input', 'textarea', 'iframe', 'object', 'embed'):
            continue
        else:
            # Check if an inline wrapper contains an image
            if child.find('img'):
                for im in list(child.find_all('img')):
                    im.extract()
                    flush(first_flush); first_flush = False
                    blocks.extend(image_block(im, base_url, image_map))
            segment.append(child)
    flush(first_flush)
    return blocks


INLINE_TAGS = {
    'a', 'abbr', 'acronym', 'b', 'bdi', 'bdo', 'big', 'br', 'cite', 'code',
    'data', 'del', 'dfn', 'em', 'font', 'i', 'ins', 'kbd', 'mark', 'q', 's',
    'samp', 'small', 'span', 'strike', 'strong', 'sub', 'sup', 'time', 'tt',
    'u', 'var', 'wbr',
}


def clone_node(node):
    if isinstance(node, NavigableString):
        return NavigableString(str(node))
    frag = BeautifulSoup(str(node), 'lxml')
    if frag.body and frag.body.contents:
        return frag.body.contents[0]
    return NavigableString(node.get_text())


def table_blocks(table_node, base_url, image_map, local_anchors, in_quote=False):
    blocks = []
    rows = []
    for child in table_node.children:
        cname = getattr(child, 'name', None)
        if cname == 'tr':
            cells = [c for c in child.children if getattr(c, 'name', None) in ('th', 'td')]
            if cells:
                rows.append(cells)
        elif cname in ('thead', 'tbody', 'tfoot'):
            direct_trs = [c for c in child.children if getattr(c, 'name', None) == 'tr']
            if direct_trs:
                for tr in direct_trs:
                    cells = [c for c in tr.children if getattr(c, 'name', None) in ('th', 'td')]
                    if cells:
                        rows.append(cells)
            else:
                direct_cells = [c for c in child.children if getattr(c, 'name', None) in ('th', 'td')]
                if direct_cells:
                    rows.append(direct_cells)
        elif cname in ('th', 'td'):
            rows.append([child])

    p = '> ' if in_quote else ''
    for cells in rows:
        nested_tables = [t for c in cells for t in c.find_all('table', recursive=False)]
        # Also catch tables wrapped in a single div/center inside a cell
        if not nested_tables:
            nested_tables = [t for c in cells for t in c.find_all('table')]
        if nested_tables:
            for c in cells:
                if c.find('table'):
                    blocks.extend(convert_node(c, base_url, image_map, local_anchors, in_quote=in_quote))
                else:
                    txt = clean(c.get_text())
                    if txt:
                        lines = inline_lines(c, base_url, prefix=p, local_anchors=local_anchors)
                        if lines:
                            blocks.append('\n'.join(lines))
            continue

        non_empty = [c for c in cells if clean(c.get_text())]
        if not non_empty:
            continue
        wrapper = BeautifulSoup('<div></div>', 'lxml').div
        for idx, c in enumerate(non_empty):
            if idx > 0:
                wrapper.append(NavigableString(' | '))
            for sub in list(c.children):
                if isinstance(sub, Comment):
                    continue
                wrapper.append(clone_node(sub))
        lines = inline_lines(wrapper, base_url, prefix=p, local_anchors=local_anchors)
        if lines:
            blocks.append('\n'.join(lines))
    return blocks


def convert_node(node, base_url, image_map, local_anchors, in_quote=False):
    blocks = []
    inline_buf = []
    p = '> ' if in_quote else ''

    def flush_inline():
        if not inline_buf:
            return
        wrapper = BeautifulSoup('<div></div>', 'lxml').div
        for item in inline_buf:
            wrapper.append(clone_node(item))
        inline_buf.clear()
        blocks.extend(paragraph_blocks(wrapper, base_url, image_map, local_anchors, prefix=p))

    for child in list(node.children):
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            if str(child).strip() or inline_buf:
                inline_buf.append(child)
            continue
        tag = child.name
        if tag in ('script', 'style', 'form', 'input', 'textarea', 'noscript', 'link', 'meta'):
            continue
        if tag in INLINE_TAGS:
            inline_buf.append(child)
            continue
        if tag == 'img':
            flush_inline()
            blocks.extend(image_block(child, base_url, image_map))
            continue

        flush_inline()
        if tag == 'hr':
            blocks.append('---')
        elif tag == 'pre':
            blocks.extend(code_block(child))
        elif tag in ('ul', 'ol'):
            lns = list_blocks(child, base_url, image_map, local_anchors, depth=0)
            if lns:
                blocks.append('\n'.join(lns))
        elif tag == 'blockquote':
            qblocks = convert_node(child, base_url, image_map, local_anchors, in_quote=True)
            blocks.extend(qblocks)
        elif re.fullmatch(r'h[1-6]', tag):
            level = max(2, min(6, int(tag[1])))
            lines = inline_lines(child, base_url, prefix='#' * level + ' ', local_anchors=local_anchors, elem_id=child.get('id'))
            if lines:
                blocks.append('\n'.join(lines))
        elif tag == 'dl':
            for sub in child.children:
                sname = getattr(sub, 'name', None)
                if sname == 'dt':
                    if sub.find('a'):
                        lines = inline_lines(sub, base_url, local_anchors=local_anchors, elem_id=sub.get('id'))
                        if lines:
                            blocks.append('\n'.join(lines))
                    else:
                        t = clean(sub.get_text())
                        if t:
                            blocks.append(safe_para_prefix(esc(t)) + '\n linkify false\n bold ' + esc(t))
                elif sname == 'dd':
                    blocks.extend(paragraph_blocks(sub, base_url, image_map, local_anchors))
        elif tag == 'table':
            blocks.extend(table_blocks(child, base_url, image_map, local_anchors, in_quote=in_quote))
        elif tag in ('div', 'section', 'article', 'center', 'tbody', 'thead', 'main', 'figure'):
            # Footnotes container in Raw Thought
            if tag == 'div' and 'footnotes' in (child.get('class') or []):
                blocks.append('## Footnotes')
                for sub in child.children:
                    if getattr(sub, 'name', None) in ('ol', 'ul'):
                        lns = list_blocks(sub, base_url, image_map, local_anchors, depth=0)
                        if lns:
                            blocks.append('\n'.join(lns))
            else:
                blocks.extend(convert_node(child, base_url, image_map, local_anchors, in_quote=in_quote))
        else:
            blocks.extend(paragraph_blocks(child, base_url, image_map, local_anchors, prefix=p))
    flush_inline()
    return blocks

def strip_weblog_chrome(soup, is_layout_a):
    content = soup.find('div', class_='content')
    if content is None:
        return soup.body or soup
    # For Layout B, remove the leading post <h1> inside div.content
    if not is_layout_a:
        first_h1 = content.find('h1')
        if first_h1 is not None:
            first_h1.decompose()
    # Remove <p class="posted"> and ALL following siblings inside div.content (comments, nav, forms, scripts)
    posted = content.find('p', class_='posted')
    if posted is not None:
        for sib in list(posted.find_next_siblings()):
            sib.decompose()
        posted.decompose()
    # Also remove any remaining comment blocks, forms, scripts, menu, address, footertag
    for sel in ['#comments_body', '#comments', '#comments_show', '.comments-head', '.comments-body', '.menu', 'form', 'script', 'style', 'address', '.footertag']:
        for el in content.select(sel):
            el.decompose()
    return content


def strip_essay_chrome(soup, fname):
    # Remove head banner, style, script, nav link back to Aaron Swartz
    for el in soup.select('script, style, #head, .footertag, form'):
        el.decompose()
    content = soup.find('div', class_='content') or soup.body or soup
    # Remove leading h1 (already printed by post-header)
    first_h1 = content.find('h1')
    if first_h1 is not None:
        first_h1.decompose()
    # Remove leading <p><a href="/">Aaron Swartz</a></p> or standalone top-level <a href="http://www.aaronsw.com/">Aaron Swartz</a>
    for child in list(content.children)[:4]:
        if getattr(child, 'name', None) == 'p' and clean(child.get_text()) == 'Aaron Swartz':
            child.decompose()
        elif getattr(child, 'name', None) == 'a' and clean(child.get_text()) == 'Aaron Swartz':
            child.decompose()
    # For IETF HTML drafts (draft-swartz-*, draft-w3c-*, rdf-mediatype.html), strip the top page-header table
    if fname.endswith('.html'):
        first_table = content.find('table')
        if first_table and 'Expires:' in first_table.get_text():
            pass  # Keep draft metadata text cleanly
    return content


def build_manifest_sources():
    disc = json.loads((SRC / 'discovered.json').read_text())
    probe_num = set(json.loads((SRC / 'probe_num.json').read_text()).keys())
    robots = (SRC / 'robots.txt').read_text()
    disallowed = {
        m.group(1).replace('.html~', '').replace('.html', '')
        for line in robots.splitlines()
        if (m := re.match(r'Disallow:\s*/weblog/([^/\s]+)', line.strip()))
    }
    excluded_exact = {'2002_01', 'commentPolicy', '001119-old', 'converter.py', 'whowriteswikipedia_fn1', 'whowriteswikipedia_fn2'}

    sources = []

    # 1. Weblog posts
    for slug in sorted(s for s, c in disc.items() if str(c) == '200'):
        if slug in disallowed or slug in probe_num or slug in excluded_exact:
            continue
        if re.search(r'\.(de|zh|ja|es|en|html)$', slug):
            continue
        sources.append({
            'kind': 'weblog',
            'slug': slug,
            'src_path': SRC / 'pages' / f'{slug}.html',
            'url': f'http://www.aaronsw.com/weblog/{slug}',
        })

    # 2. About post (only if not already included from discovered.json)
    if not any(s['slug'] == 'about' for s in sources):
        sources.append({
            'kind': 'about',
            'slug': 'about',
            'src_path': SRC / 'about.html',
            'url': 'http://www.aaronsw.com/weblog/about',
        })

    # 3. 25 /2002/ Writing essays + 3 /2002/howto/ tutorials
    essay_url_overrides = {
        '6171talk': 'http://www.aaronsw.com/2002/6171talk/',
        'howto': 'http://www.aaronsw.com/2002/howto/',
        'howto_cvs': 'http://www.aaronsw.com/2002/howto/cvs',
        'howto_passwords': 'http://www.aaronsw.com/2002/howto/passwords',
        'howto_stream': 'http://www.aaronsw.com/2002/howto/stream',
    }
    for p in sorted((SRC / 'essays').iterdir()):
        if not p.is_file():
            continue
        fname = p.name
        url = essay_url_overrides.get(fname, f'http://www.aaronsw.com/2002/{fname}')
        slug = '2002-' + kebab_slug(fname)
        sources.append({
            'kind': 'essay',
            'slug': slug,
            'fname': fname,
            'src_path': p,
            'url': url,
        })

    return sources


def download_one_image(url):
    h = hashlib.sha1(url.encode('utf-8')).hexdigest()[:10]
    parsed_ext = Path(urlparse(url).path).suffix.lower()
    if parsed_ext not in ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg'):
        parsed_ext = ''
    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = (resp.headers.get('Content-Type') or '').split(';')[0].strip().lower()
            data = resp.read(15 * 1024 * 1024)
            if resp.status != 200 or not data:
                return url, {'status': resp.status, 'local': None}
            # Verify it's actually an image (not an HTML 404/parking page)
            if ctype.startswith('text/html') or data[:15].lstrip().lower().startswith((b'<!doctype', b'<html')):
                return url, {'status': 'html-not-image', 'local': None}
            ext = parsed_ext or (mimetypes.guess_extension(ctype) or '.bin')
            if ext == '.jpe':
                ext = '.jpg'
            if ext == '.bin':
                # Sniff magic bytes
                if data.startswith(b'\x89PNG'): ext = '.png'
                elif data.startswith(b'\xff\xd8'): ext = '.jpg'
                elif data.startswith(b'GIF8'): ext = '.gif'
                else: return url, {'status': 'unknown-type', 'local': None}
            fname = f'img-{h}{ext}'
            (ASSETS / fname).write_bytes(data)
            return url, {'status': 200, 'local': f'assets/{fname}', 'bytes': len(data)}
    except Exception as exc:
        return url, {'status': f'error:{type(exc).__name__}', 'local': None}


def collect_and_download_images(sources):
    ASSETS.mkdir(parents=True, exist_ok=True)
    img_urls = set()
    for item in sources:
        if item['slug'] == '001600':
            continue
        raw = item['src_path'].read_text(errors='replace')
        soup = BeautifulSoup(raw, 'lxml')
        if item['kind'] in ('weblog', 'about'):
            is_a = bool(soup.find(id='banner'))
            container = strip_weblog_chrome(soup, is_a)
        else:
            container = strip_essay_chrome(soup, item['fname'])
        for img in container.find_all('img'):
            src = (img.get('src') or '').strip()
            if src:
                img_urls.add(urljoin(item['url'], src))

    cache_path = ORIGINALS / 'images.json'
    if cache_path.exists():
        cached = json.loads(cache_path.read_text())
        if all(u in cached for u in img_urls):
            ok_imgs = sum(1 for v in cached.values() if v.get('local'))
            print(f'Reusing cached originals/images.json ({ok_imgs}/{len(cached)} local images).')
            return cached
    print(f'Found {len(img_urls)} unique article image URLs; downloading...')
    image_map = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for url, info in pool.map(download_one_image, sorted(img_urls)):
            image_map[url] = info
    ok_imgs = sum(1 for v in image_map.values() if v.get('local'))
    print(f'Downloaded {ok_imgs}/{len(img_urls)} article images into assets/.')
    (ORIGINALS / 'images.json').write_text(json.dumps(image_map, indent=2, sort_keys=True) + '\n')
    return image_map


def extract_title(soup, item):
    if item['slug'] == '001600':
        return 'Stanford: You Really Don\u2019t Have To Read This'
    if item['kind'] in ('weblog', 'about'):
        banner = soup.find(id='banner')
        if banner and banner.find('h1'):
            t = clean(banner.find('h1').get_text())
            if t:
                return t
        content = soup.find('div', class_='content')
        if content and content.find('h1'):
            t = clean(content.find('h1').get_text())
            if t:
                return t
        if soup.title:
            t = clean(soup.title.get_text())
            t = re.sub(r"\s*\(Aaron Swartz(?:: The Weblog|'s Raw Thought)\)\s*$", '', t)
            if t:
                return t
    else:
        if soup.find('h1'):
            t = clean(soup.find('h1').get_text())
            if t:
                return t
        if soup.title:
            t = clean(soup.title.get_text())
            if t:
                return t
    return item['slug']


def fold_wikipedia_footnotes(body_blocks, base_url, image_map):
    blocks = list(body_blocks)
    blocks.append('## Footnotes')
    for idx, fn_slug in [(1, 'whowriteswikipedia_fn1'), (2, 'whowriteswikipedia_fn2')]:
        fn_path = SRC / 'pages' / f'{fn_slug}.html'
        if not fn_path.exists():
            continue
        fn_soup = BeautifulSoup(fn_path.read_text(errors='replace'), 'lxml')
        fn_content = fn_soup.find('div', class_='content') or fn_soup.body
        # Strip [ <- Back to the article ] paragraphs
        for p in list(fn_content.find_all('p')):
            if 'Back to the article' in p.get_text():
                p.decompose()
        blocks.append(f'### Footnote {idx}\n id fn{idx}')
        blocks.extend(convert_node(fn_content, base_url, image_map, local_anchors={'fn1', 'fn2'}))
    return blocks


def main():
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    HTML_BACKUP.mkdir(parents=True, exist_ok=True)
    sources = build_manifest_sources()
    image_map = collect_and_download_images(sources)

    manifest = []
    pages_meta = []

    for item in sources:
        slug = item['slug']
        url = item['url']
        raw = item['src_path'].read_text(errors='replace')
        # Save original HTML copy under originals/html/<slug>.html
        (HTML_BACKUP / f'{slug}.html').write_text(raw)

        if slug == '001600':
            title = extract_title(None, item)
            body = esc(clean(raw)) + '\n linkify false'
            entry = {'slug': slug, 'title': title, 'date': '', 'undated': True, 'url': url}
            (ORIGINALS / f'{slug}.scroll').write_text(body.strip() + '\n')
            manifest.append(entry)
            pages_meta.append({'slug': slug, 'kind': 'raw', 'url': url})
            continue

        soup = BeautifulSoup(raw, 'lxml')
        title = extract_title(soup, item)

        # Determine date
        if item['kind'] == 'weblog':
            pub_date = parse_date_str(raw)
        elif item['kind'] == 'about':
            pub_date = parse_date_str(raw)
        else:
            # /2002/ essays: only use explicit stated publication date (e.g., toasterTinkers 2002-08-03)
            pub_date = '2002-08-03' if item['fname'] == 'toasterTinkers' else ''

        if item['kind'] in ('weblog', 'about'):
            is_a = bool(soup.find(id='banner'))
            container = strip_weblog_chrome(soup, is_a)
            kind = 'weblog_a' if is_a else 'weblog_b'
        else:
            container = strip_essay_chrome(soup, item['fname'])
            kind = 'essay'

        # Collect valid anchor ids inside this container so #fragment links are verified
        local_anchors = {el.get('id') for el in container.find_all(id=True) if el.get('id')}
        if slug == 'whowriteswikipedia':
            local_anchors.update({'fn1', 'fn2'})

        blocks = convert_node(container, url, image_map, local_anchors)
        if slug == 'whowriteswikipedia':
            blocks = fold_wikipedia_footnotes(blocks, url, image_map)

        # Drop any #fragment link directives whose target id was not emitted in the Scroll body
        emitted_ids = set(re.findall(r'^\s+id\s+(\S+)', '\n'.join(blocks), re.M))
        cleaned_blocks = []
        for b in blocks:
            out_lines = []
            for ln in b.splitlines():
                m = re.match(r'^\s+link\s+#(\S+)\s+', ln)
                if m and m.group(1) not in emitted_ids:
                    continue
                out_lines.append(ln)
            cleaned_blocks.append('\n'.join(out_lines))
        blocks = cleaned_blocks

        body = '\n\n'.join(b for b in blocks if b.strip()).strip()
        if not body:
            body = esc(title) + '\n linkify false'

        (ORIGINALS / f'{slug}.scroll').write_text(body + '\n')
        entry = {'slug': slug, 'title': title, 'date': pub_date, 'url': url}
        if not pub_date:
            entry['undated'] = True
        manifest.append(entry)
        pages_meta.append({'slug': slug, 'kind': kind, 'url': url})

    # Sort archive.json: dated newest-first or chronological (bu template uses chronological + orderBy -year -date in Scroll)
    manifest.sort(key=lambda p: (bool(p.get('undated')), p.get('date') or '9999-99-99', p['slug']))
    (ROOT / 'archive.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    (ORIGINALS / 'pages.json').write_text(json.dumps(pages_meta, indent=2, ensure_ascii=False) + '\n')
    dated = [p for p in manifest if not p.get('undated')]
    undated = [p for p in manifest if p.get('undated')]
    dates = sorted(p['date'] for p in dated)
    print(f'Converted {len(manifest)} articles ({len(dated)} dated: {dates[0]} to {dates[-1]}; {len(undated)} undated).')


if __name__ == '__main__':
    main()
