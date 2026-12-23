"""Google Ads Transparency Center: request building and response parsing.

The site talks to its own JSON RPC endpoints (POST /anji/_/rpc/...). Requests are form-encoded
`f.req=<json>` and need the `X-Same-Domain: 1` header. No cookies or login.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .countries import BY_GEO, COUNTRIES

SITE = 'https://adstransparency.google.com'
RPC_SUGGEST = '/anji/_/rpc/SearchService/SearchSuggestions'
RPC_SEARCH = '/anji/_/rpc/SearchService/SearchCreatives'
RPC_CREATIVE = '/anji/_/rpc/LookupService/GetCreativeById'

FORMATS = {1: 'TEXT', 2: 'IMAGE', 3: 'VIDEO'}
FORMAT_IDS = {v: k for k, v in FORMATS.items()}
PLATFORMS = {1: 'GOOGLE_PLAY', 2: 'GOOGLE_MAPS', 3: 'GOOGLE_SEARCH', 4: 'GOOGLE_SHOPPING', 5: 'YOUTUBE'}
PLATFORM_IDS = {v: k for k, v in PLATFORMS.items()}
PLATFORM_ALIASES = {'PLAY': 'GOOGLE_PLAY', 'MAPS': 'GOOGLE_MAPS', 'SEARCH': 'GOOGLE_SEARCH',
                    'SHOPPING': 'GOOGLE_SHOPPING', 'YT': 'YOUTUBE'}
TARGETING = {'1': 'demographics', '2': 'locations', '3': 'contextualSignals', '5': 'customerLists'}
AR_RE = re.compile(r'\bAR\d{10,}\b')
CR_RE = re.compile(r'\bCR\d{10,}\b')


def dumps(obj: Any) -> str:
    return json.dumps(obj, separators=(',', ':'))


# ---------------------------------------------------------------- values

def ts(v: Any) -> str | None:
    """{'1': '1797923896', '2': nanos} -> ISO datetime (UTC)."""
    if isinstance(v, dict) and v.get('1'):
        try:
            return datetime.fromtimestamp(int(v['1']), tz=timezone.utc).isoformat(timespec='seconds')
        except (TypeError, ValueError, OSError):
            return None
    return None


def ymd(v: Any) -> str | None:
    """20261221 -> '2026-12-21'."""
    try:
        s = str(int(v))
        return date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except (TypeError, ValueError):
        return None


def to_int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def platform_name(pid: Any) -> str | None:
    p = to_int(pid)
    return PLATFORMS.get(p, f'PLATFORM_{p}') if p is not None else None


def region_info(geo: Any) -> tuple[str | None, str | None]:
    g = to_int(geo)
    if g is None:
        return None, None
    code, name = BY_GEO.get(g, (None, None))
    return code, name


def geo_id(country: str) -> int | None:
    c = (country or '').strip().upper()
    if c in COUNTRIES:
        return COUNTRIES[c][0]
    if c.isdigit():
        return int(c)
    return None


# ---------------------------------------------------------------- requests

def search_request(filters: dict[str, Any], page_size: int, token: str | None) -> dict[str, Any]:
    req: dict[str, Any] = {'2': page_size, '3': filters, '7': {'1': 1}}
    if token:
        req['4'] = token
    return req


def build_filters(*, domain: str | None = None, advertiser_ids: list[str] | None = None,
                  countries: list[str] | None = None, fmt: str | None = None,
                  platform: str | None = None, start: str | None = None, end: str | None = None
                  ) -> dict[str, Any]:
    f: dict[str, Any] = {}
    if domain:
        f['12'] = {'1': domain, '2': True}
    if advertiser_ids:
        f['13'] = {'1': advertiser_ids}
    geos = [g for g in (geo_id(c) for c in countries or []) if g]
    if geos:
        f['8'] = geos
    if fmt and fmt.upper() in FORMAT_IDS:
        f['4'] = FORMAT_IDS[fmt.upper()]
    if platform:
        p = PLATFORM_ALIASES.get(platform.upper(), platform.upper())
        if p in PLATFORM_IDS:
            f['14'] = [PLATFORM_IDS[p]]
    if start:
        f['6'] = int(start.replace('-', '')[:8])
    if end:
        f['7'] = int(end.replace('-', '')[:8])
    return f


def creative_request(advertiser_id: str, creative_id: str) -> dict[str, Any]:
    return {'1': advertiser_id, '2': creative_id, '5': {'1': 1}}


# ---------------------------------------------------------------- input URLs

def parse_site_url(url: str) -> dict[str, Any] | None:
    """Ads Transparency Center URLs -> {'advertiserId'?, 'creativeId'?, 'domain'?, 'region'?, ...}."""
    try:
        p = urlsplit(url if '://' in url else 'https://' + url)
    except ValueError:
        return None
    if not (p.hostname or '').endswith('adstransparency.google.com'):
        return None
    q = {k: v[0] for k, v in parse_qs(p.query).items() if v}
    out: dict[str, Any] = {}
    m = AR_RE.search(p.path)
    if m:
        out['advertiserId'] = m.group(0)
    m = CR_RE.search(p.path)
    if m:
        out['creativeId'] = m.group(0)
    if q.get('domain'):
        out['domain'] = q['domain']
    region = q.get('region')
    if region and region.lower() != 'anywhere':
        out['region'] = region.upper()
    if q.get('format'):
        out['format'] = q['format'].upper()
    if q.get('platform'):
        out['platform'] = q['platform'].upper()
    if q.get('start-date'):
        out['startDate'] = q['start-date']
    if q.get('end-date'):
        out['endDate'] = q['end-date']
    return out or None


# ---------------------------------------------------------------- responses

def parse_suggestions(resp: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for s in resp.get('1') or []:
        a = s.get('1')
        if a:
            rng = ((a.get('4') or {}).get('2') or {})
            out.append({'type': 'advertiser', 'name': a.get('1'), 'advertiserId': a.get('2'), 'country': a.get('3'),
                        'adsMin': to_int(rng.get('1')), 'adsMax': to_int(rng.get('2'))})
        elif s.get('2'):
            out.append({'type': 'domain', 'domain': (s['2'] or {}).get('1')})
    return out


IMG_SRC = re.compile(r'<img[^>]+src="([^"]+)"[^>]*?(?:height="([\d.]+)")?[^>]*?(?:width="([\d.]+)")?', re.I)


def parse_content(content: dict[str, Any] | None) -> dict[str, Any]:
    """A creative's preview: either an image (rendered ad) or a preview script URL."""
    out: dict[str, Any] = {'previewUrl': None, 'imageUrl': None, 'imageWidth': None, 'imageHeight': None}
    if not isinstance(content, dict):
        return out
    js = (content.get('1') or {}).get('4')
    if js:
        out['previewUrl'] = js
    raw = (content.get('3') or {}).get('2')
    if raw:
        m = re.search(r'src="([^"]+)"', raw)
        if m:
            out['imageUrl'] = html.unescape(m.group(1))
        h = re.search(r'height="([\d.]+)"', raw)
        w = re.search(r'width="([\d.]+)"', raw)
        out['imageHeight'] = float(h.group(1)) if h else None
        out['imageWidth'] = float(w.group(1)) if w else None
    return out


def ad_url(advertiser_id: str, creative_id: str, region: str | None = None) -> str:
    return f'{SITE}/advertiser/{advertiser_id}/creative/{creative_id}' + (f'?region={region}' if region else '')


def parse_search(resp: dict[str, Any], region: str | None = None) -> dict[str, Any]:
    ads = []
    for c in resp.get('1') or []:
        adv, cr = c.get('1'), c.get('2')
        if not adv or not cr:
            continue
        item = {
            'creativeId': cr,
            'advertiserId': adv,
            'advertiserName': c.get('12'),
            'domain': c.get('14'),
            'format': FORMATS.get(to_int(c.get('4')), None),
            'adUrl': ad_url(adv, cr, region),
            'firstShown': ts(c.get('6')),
            'lastShown': ts(c.get('7')),
            'daysShown': to_int(c.get('13')),
        }
        item.update(parse_content(c.get('3')))
        ads.append(item)
    return {'ads': ads, 'token': resp.get('2') or None,
            'totalMin': to_int(resp.get('4')), 'totalMax': to_int(resp.get('5'))}


def parse_region(r: dict[str, Any]) -> dict[str, Any]:
    code, name = region_info(r.get('1'))
    platforms = [{'platform': platform_name(p.get('1')), 'impressionsMin': to_int(p.get('2')),
                  'impressionsMax': to_int(p.get('3'))} for p in r.get('8') or []]
    return {'regionCode': code, 'regionName': name, 'geoId': to_int(r.get('1')),
            'firstShown': ymd(r.get('4')), 'lastShown': ymd(r.get('5')),
            'impressionsMin': to_int(r.get('2')), 'impressionsMax': to_int(r.get('3')),
            'impressionsByPlatform': platforms}


def parse_creative(resp: dict[str, Any]) -> dict[str, Any] | None:
    d = resp.get('1')
    if not isinstance(d, dict):
        return None
    out: dict[str, Any] = {}
    out['advertiserName'] = (d.get('22') or {}).get('1')
    out['format'] = FORMATS.get(to_int(d.get('8')))
    variants = [parse_content(v) for v in d.get('5') or []]
    out['variants'] = variants
    out['variantCount'] = len(variants)
    regions = [parse_region(r) for r in d.get('17') or [] if isinstance(r, dict)]
    regions.sort(key=lambda r: (-(r['impressionsMax'] or 0), r['regionName'] or ''))
    out['regions'] = regions
    out['regionCodes'] = [r['regionCode'] for r in regions if r['regionCode']]
    eu = d.get('19') or {}
    out['impressionsMin'] = to_int(eu.get('2'))
    out['impressionsMax'] = to_int(eu.get('3'))
    out['impressionsByPlatform'] = [{'platform': platform_name(p.get('1')), 'impressionsMin': to_int(p.get('2')),
                                     'impressionsMax': to_int(p.get('3'))} for p in eu.get('8') or []]
    out['impressionsPeriodStart'] = ymd(eu.get('4'))
    out['impressionsPeriodEnd'] = ymd(eu.get('5'))
    targeting = {}
    for key, name in TARGETING.items():
        t = ((d.get('13') or {}).get('4') or {}).get(key)
        if isinstance(t, dict):
            targeting[name] = {'included': bool(t.get('1')), 'excluded': bool(t.get('2'))}
    out['targeting'] = targeting or None
    topic = ((d.get('16') or {}).get('1') or {}).get('1')
    out['topicId'] = to_int(topic)
    if d.get('4'):
        out['lastShown'] = ts(d.get('4'))
    firsts = [r['firstShown'] for r in regions if r['firstShown']]
    lasts = [r['lastShown'] for r in regions if r['lastShown']]
    out['firstShownDate'] = min(firsts) if firsts else None
    out['lastShownDate'] = max(lasts) if lasts else None
    return out


# ---------------------------------------------------------------- preview script (ad text, sitelinks, video)

_HEX = re.compile(r'\\x([0-9a-fA-F]{2})')


def _unescape_js(s: str) -> str:
    return _HEX.sub(lambda m: chr(int(m.group(1), 16)), s)


def _balanced(s: str, start: int) -> str | None:
    """Returns s[start:end] for the bracketed JSON value starting at s[start] ('[' or '{')."""
    depth, in_str, esc = 0, False, False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in '[{':
            depth += 1
        elif ch in ']}':
            depth -= 1
            if depth == 0:
                return s[start:i + 1]
    return None


def _strings(x: Any) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, list):
        out = []
        for y in x:
            out.extend(_strings(y))
        return out
    return []


def parse_preview_script(js: str) -> dict[str, Any]:
    """Extracts what the ad says from the preview script used by the site to render text/video ads."""
    out: dict[str, Any] = {}
    s = _unescape_js(js)
    m = re.search(r'"361903925":\[', s)
    if m:
        arr_txt = _balanced(s, m.end() - 1)
        try:
            arr = json.loads(arr_txt) if arr_txt else None
        except ValueError:
            arr = None
        if isinstance(arr, list):
            def at(i: int) -> Any:
                return arr[i] if len(arr) > i else None
            out['headline'] = html.unescape(at(7)) if isinstance(at(7), str) else None
            out['displayUrl'] = html.unescape(at(8)) if isinstance(at(8), str) else None
            out['description'] = html.unescape(at(9)) if isinstance(at(9), str) else None
            extra = next((x for x in arr if isinstance(x, dict)), None) or {}
            links = extra.get('31')
            if isinstance(links, list) and len(links) > 2 and isinstance(links[2], list):
                out['sitelinks'] = [html.unescape(t) for t in (_strings(x)[0] if _strings(x) else None
                                                               for x in links[2]) if t]
            if isinstance(links, list) and len(links) > 3 and isinstance(links[3], dict):
                biz = links[3].get('131')
                if isinstance(biz, list) and len(biz) > 1:
                    names = _strings(biz[1])
                    out['businessName'] = names[0] if names else None
    vids = re.findall(r'(?:ytimg\.com/vi/|youtube\.com/(?:watch\?v=|embed/))([A-Za-z0-9_-]{11})', s)
    if vids:
        vid = vids[0]
        out['youtubeVideoId'] = vid
        out['youtubeUrl'] = f'https://www.youtube.com/watch?v={vid}'
        out['videoThumbnailUrl'] = f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg'
    if 'headline' not in out:
        # Image/HTML5 ads: collect visible ad text when the script carries it
        texts = re.findall(r'"(?:headline|title|description|longHeadline)":"([^"]{3,200})"', s)
        if texts:
            out['headline'] = texts[0]
    imgs = re.findall(r'https://tpc\.googlesyndication\.com/(?:simgad|archive/simgad)/\d+', s)
    if imgs:
        out['assetImageUrls'] = list(dict.fromkeys(imgs))[:10]
    return out
