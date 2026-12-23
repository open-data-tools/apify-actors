"""Site-level checks done once per website: robots.txt, sitemap, llms.txt, AI crawler access."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

import httpx

AI_BOTS = ['GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-SearchBot', 'PerplexityBot',
           'Google-Extended', 'Applebot-Extended', 'CCBot', 'Bytespider', 'meta-externalagent']
MAX_BODY = 5 * 1024 * 1024


def is_public_host(host: str) -> bool:
    h = (host or '').strip('[]').lower()
    if not h or h == 'localhost' or h.endswith(('.localhost', '.internal', '.local')) or ('.' not in h and ':' not in h):
        return False
    try:
        return ipaddress.ip_address(h).is_global
    except ValueError:
        return True


def normalize_url(raw: str) -> str | None:
    s = (raw or '').strip()
    if not s or ' ' in s:
        return None
    if '://' not in s:
        s = 'https://' + s
    try:
        parts = urlsplit(s)
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https') or not parts.hostname or not is_public_host(parts.hostname):
        return None
    if not parts.path:
        s = s + '/'
    return s.split('#')[0]


def origin(url: str) -> str:
    p = urlsplit(url)
    return f'{p.scheme}://{p.netloc}'


async def guard_request(request: httpx.Request) -> None:
    """httpx hook: refuse any request, redirect hops included, to a non-public address."""
    if request.url.scheme not in ('http', 'https') or not is_public_host(request.url.host):
        raise httpx.UnsupportedProtocol(f'Refused non-public address {request.url.host}')


async def fetch_text(client: httpx.AsyncClient, url: str, limit: int = MAX_BODY) -> tuple[int | None, str, httpx.Response | None]:
    """GET with a size cap. Returns (status, text, response) or (None, error, None)."""
    try:
        async with client.stream('GET', url) as resp:
            buf = bytearray()
            async for chunk in resp.aiter_bytes():
                buf.extend(chunk)
                if len(buf) > limit:
                    break
            enc = resp.encoding or 'utf-8'
            try:
                text = bytes(buf[:limit]).decode(enc, errors='replace')
            except LookupError:
                text = bytes(buf[:limit]).decode('utf-8', errors='replace')
            return resp.status_code, text, resp
    except httpx.HTTPError as e:
        return None, error_text(e), None


def error_text(e: Exception) -> str:
    if isinstance(e, httpx.TimeoutException):
        return 'Timed out'
    if isinstance(e, httpx.ConnectError):
        m = str(e).lower()
        if 'name or service' in m or 'getaddrinfo' in m or 'name resolution' in m or 'nodename' in m:
            return 'DNS error: domain not found'
        if 'certificate' in m or 'ssl' in m:
            return 'SSL/TLS certificate error'
        return 'Could not connect'
    if isinstance(e, httpx.TooManyRedirects):
        return 'Too many redirects'
    if isinstance(e, httpx.UnsupportedProtocol):
        return 'Redirected to a non-public address, refused'
    return f'{type(e).__name__}: {str(e)[:150]}'


def parse_robots(text: str) -> dict:
    """Returns sitemap lines and, per user-agent token (lowercase), whether the whole site is disallowed."""
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    sitemaps: list[str] = []
    last_was_agent = False
    for line in text.splitlines():
        line = line.split('#', 1)[0].strip()
        if ':' not in line:
            continue
        key, val = (x.strip() for x in line.split(':', 1))
        key = key.lower()
        if key == 'user-agent':
            if not last_was_agent and (agents or rules):
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(val.lower())
            last_was_agent = True
        elif key in ('allow', 'disallow'):
            rules.append((key, val))
            last_was_agent = False
        elif key == 'sitemap' and val:
            sitemaps.append(val)
        else:
            last_was_agent = False
    if agents or rules:
        groups.append((agents, rules))
    return {'groups': groups, 'sitemaps': sitemaps}


def blocks_root(parsed: dict, bot: str) -> bool:
    """True if robots.txt disallows '/' for this bot (most specific matching group wins, like Google)."""
    b = bot.lower()
    chosen = None
    for agents, rules in parsed['groups']:
        if b in agents:
            chosen = rules if chosen is None else chosen + rules
    if chosen is None:
        for agents, rules in parsed['groups']:
            if '*' in agents:
                chosen = rules if chosen is None else chosen + rules
    if not chosen:
        return False
    dis = any(k == 'disallow' and v == '/' for k, v in chosen)
    allow_root = any(k == 'allow' and v in ('/', '/$') for k, v in chosen)
    return dis and not allow_root


async def audit_site(client: httpx.AsyncClient, site: str) -> dict:
    status, text, _ = await fetch_text(client, site + '/robots.txt', limit=512 * 1024)
    has_robots = status == 200 and '<html' not in text[:500].lower()
    parsed = parse_robots(text) if has_robots else {'groups': [], 'sitemaps': []}
    sitemaps = parsed['sitemaps']
    sitemap_ok = False
    for sm in (sitemaps[:3] or [site + '/sitemap.xml', site + '/sitemap_index.xml']):
        st, body, _ = await fetch_text(client, sm, limit=64 * 1024)
        if st == 200 and ('<urlset' in body or '<sitemapindex' in body or body.lstrip().startswith('\x1f')):
            sitemap_ok = True
            break
    st, body, _ = await fetch_text(client, site + '/llms.txt', limit=64 * 1024)
    has_llms = st == 200 and bool(body.strip()) and '<html' not in body[:500].lower()
    blocked = [b for b in AI_BOTS if blocks_root(parsed, b)] if has_robots else []
    return {
        'robotsTxt': has_robots,
        'robotsBlocksAll': has_robots and blocks_root(parsed, 'Googlebot'),
        'sitemapInRobots': bool(sitemaps),
        'sitemapFound': sitemap_ok,
        'llmsTxt': has_llms,
        'aiBotsBlocked': blocked,
    }
