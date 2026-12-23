"""Parses one HTML page into SEO facts using only the standard library."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

VOID_SKIP = {'script', 'style', 'noscript', 'template', 'svg'}


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str | None = None
        self._in_title = False
        self.metas: list[dict[str, str]] = []
        self.links: list[dict[str, str]] = []  # <link>
        self.anchors: list[str] = []
        self.images: list[dict[str, str | None]] = []
        self.headings: dict[str, list[str]] = {f'h{i}': [] for i in range(1, 7)}
        self._heading: str | None = None
        self._heading_text: list[str] = []
        self.lang: str | None = None
        self.jsonld: list[str] = []
        self._in_jsonld = False
        self._jsonld_buf: list[str] = []
        self._skip_depth = 0
        self.text: list[str] = []
        self.scripts_src: list[str] = []
        self.iframes: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or '') for k, v in attrs}
        if tag == 'html' and a.get('lang'):
            self.lang = a['lang'].strip()
        elif tag == 'title' and self.title is None:
            self._in_title = True
            self.title = ''
        elif tag == 'meta':
            self.metas.append(a)
        elif tag == 'link':
            self.links.append(a)
        elif tag == 'a' and a.get('href'):
            self.anchors.append(a['href'])
        elif tag == 'img':
            self.images.append({'src': a.get('src') or a.get('data-src') or '', 'alt': a['alt'] if 'alt' in a else None})
        elif tag in self.headings:
            self._heading, self._heading_text = tag, []
        elif tag == 'script':
            if 'ld+json' in a.get('type', '').lower():
                self._in_jsonld, self._jsonld_buf = True, []
            elif a.get('src'):
                self.scripts_src.append(a['src'])
        elif tag == 'iframe' and a.get('src'):
            self.iframes.append(a['src'])
        if tag in VOID_SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        elif tag == self._heading:
            self.headings[tag].append(' '.join(''.join(self._heading_text).split()))
            self._heading = None
        if tag == 'script' and self._in_jsonld:
            self.jsonld.append(''.join(self._jsonld_buf))
            self._in_jsonld = False
        if tag in VOID_SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._in_title:
            self.title = (self.title or '') + data
            return
        if self._heading:
            self._heading_text.append(data)
        if not self._skip_depth:
            self.text.append(data)


def _meta(c: _Collector, key: str, attr: str = 'name') -> str | None:
    for m in c.metas:
        if m.get(attr, '').lower() == key:
            return m.get('content', '').strip()
    return None


def _schema_types(blocks: list[str]) -> tuple[list[str], int]:
    types: list[str] = []
    invalid = 0

    def walk(node):
        if isinstance(node, dict):
            t = node.get('@type')
            for x in (t if isinstance(t, list) else [t]):
                if isinstance(x, str) and x not in types:
                    types.append(x)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for b in blocks:
        try:
            walk(json.loads(b))
        except (ValueError, RecursionError):
            invalid += 1
    return types, invalid


def parse_page(html: str, url: str) -> dict:
    c = _Collector()
    try:
        c.feed(html)
        c.close()
    except Exception:  # noqa: BLE001 - malformed HTML, keep what was read
        pass
    host = (urlsplit(url).hostname or '').lower().removeprefix('www.')
    internal, external = set(), set()
    for href in c.anchors:
        h = href.strip()
        if not h or h.startswith(('#', 'mailto:', 'tel:', 'javascript:')):
            continue
        full = urljoin(url, h).split('#')[0]
        lh = (urlsplit(full).hostname or '').lower().removeprefix('www.')
        if urlsplit(full).scheme not in ('http', 'https'):
            continue
        (internal if lh == host else external).add(full)
    canon = next((l.get('href') for l in c.links if 'canonical' in l.get('rel', '').lower().split()), None)
    hreflang = sorted({l.get('hreflang') for l in c.links
                       if 'alternate' in l.get('rel', '').lower() and l.get('hreflang')})
    robots = (_meta(c, 'robots') or '').lower()
    words = len(re.findall(r'\w+', ' '.join(c.text)))
    types, bad_jsonld = _schema_types(c.jsonld)
    is_https = url.lower().startswith('https://')
    mixed = 0
    if is_https:
        mixed = sum(1 for s in [i['src'] or '' for i in c.images] + c.scripts_src + c.iframes
                    if s.lower().startswith('http://'))
    title = ' '.join((c.title or '').split()) or None
    return {
        'title': title,
        'titleLength': len(title) if title else 0,
        'metaDescription': _meta(c, 'description'),
        'metaDescriptionLength': len(_meta(c, 'description') or ''),
        'h1': c.headings['h1'][:5],
        'h1Count': len(c.headings['h1']),
        'h2Count': len(c.headings['h2']),
        'canonical': urljoin(url, canon) if canon else None,
        'metaRobots': robots or None,
        'noindex': 'noindex' in robots,
        'lang': c.lang,
        'hasViewport': _meta(c, 'viewport') is not None,
        'openGraph': {k: _meta(c, f'og:{k}', 'property') for k in ('title', 'description', 'image')},
        'twitterCard': _meta(c, 'twitter:card'),
        'hreflang': hreflang,
        'structuredDataTypes': types,
        'invalidJsonLd': bad_jsonld,
        'wordCount': words,
        'imageCount': len(c.images),
        'imagesMissingAlt': sum(1 for i in c.images if i['alt'] is None),
        'internalLinks': len(internal),
        'externalLinks': len(external),
        'mixedContent': mixed,
        '_internal': sorted(internal),
    }
