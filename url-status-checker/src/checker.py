"""Checks one URL: status code, redirect chain, final URL, timing. No page bodies are downloaded."""

from __future__ import annotations

import ipaddress
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

REDIRECT_CODES = {301, 302, 303, 307, 308}
# Servers that refuse or mishandle HEAD; retry those with GET.
HEAD_FALLBACK_CODES = {400, 403, 404, 405, 406, 429, 500, 501, 502, 503}
DEFAULT_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')


def normalize_url(raw: str) -> str | None:
    s = (raw or '').strip()
    if not s:
        return None
    if '://' not in s:
        s = 'https://' + s
    try:
        parts = urlsplit(s)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https') or not host or ' ' in s:
        return None
    if not is_public_host(host):
        return None
    return s


def is_public_host(host: str) -> bool:
    """Refuse localhost and private/internal IP literals (the Actor runs on shared cloud machines)."""
    h = host.strip('[]').lower()
    if h == 'localhost' or h.endswith('.localhost') or h.endswith('.internal') or '.' not in h and ':' not in h:
        return False
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return True
    return ip.is_global


def _error_text(e: Exception) -> str:
    name = type(e).__name__
    if isinstance(e, httpx.ConnectTimeout):
        return 'Connection timed out'
    if isinstance(e, httpx.ReadTimeout):
        return 'Server did not answer in time'
    if isinstance(e, httpx.ConnectError):
        msg = str(e).lower()
        if 'name or service not known' in msg or 'nodename' in msg or 'getaddrinfo' in msg or 'name resolution' in msg:
            return 'DNS error: domain not found'
        if 'certificate' in msg or 'ssl' in msg:
            return 'SSL/TLS certificate error'
        return 'Could not connect'
    if isinstance(e, httpx.TooManyRedirects):
        return 'Too many redirects'
    return f'{name}: {str(e)[:150]}'


async def _request(client: httpx.AsyncClient, url: str, use_head: bool) -> tuple[httpx.Response, str]:
    if use_head:
        resp = await client.head(url)
        if resp.status_code not in HEAD_FALLBACK_CODES:
            return resp, 'HEAD'
    # Stream so the body is never downloaded.
    req = client.build_request('GET', url)
    resp = await client.send(req, stream=True)
    await resp.aclose()
    return resp, 'GET'


async def check_url(client: httpx.AsyncClient, url: str, *, follow: bool = True,
                    max_redirects: int = 10, use_head: bool = True) -> dict[str, Any]:
    started = time.perf_counter()
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    current = url
    row: dict[str, Any] = {
        'url': url, 'statusCode': None, 'finalUrl': None, 'finalStatusCode': None,
        'redirectCount': 0, 'redirectChain': chain, 'isRedirect': False, 'isRedirectLoop': False,
        'isBroken': False, 'responseTimeMs': None, 'contentType': None, 'contentLength': None,
        'server': None, 'method': None, 'error': None,
        'checkedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }
    try:
        while True:
            seen.add(current)
            resp, method = await _request(client, current, use_head)
            code = resp.status_code
            if row['statusCode'] is None:
                row['statusCode'] = code
                row['method'] = method
            location = resp.headers.get('location')
            if code in REDIRECT_CODES and location and follow:
                nxt = urljoin(current, location)
                chain.append({'url': current, 'statusCode': code, 'location': nxt})
                if nxt in seen:
                    row['isRedirectLoop'] = True
                    row['error'] = 'Redirect loop'
                    break
                if len(chain) > max_redirects:
                    row['error'] = f'More than {max_redirects} redirects'
                    break
                host = urlsplit(nxt).hostname or ''
                if urlsplit(nxt).scheme not in ('http', 'https') or not is_public_host(host):
                    row['error'] = 'Redirects to a non-public or non-web address (not followed)'
                    break
                current = nxt
                continue
            row['finalUrl'] = current
            row['finalStatusCode'] = code
            row['contentType'] = (resp.headers.get('content-type') or '').split(';')[0].strip() or None
            cl = resp.headers.get('content-length')
            row['contentLength'] = int(cl) if cl and cl.isdigit() else None
            row['server'] = resp.headers.get('server')
            break
    except Exception as e:  # noqa: BLE001 - every failure is reported in the row
        row['error'] = _error_text(e)
    row['redirectCount'] = len(chain)
    row['isRedirect'] = bool(chain)
    final = row['finalStatusCode']
    row['isBroken'] = bool(row['error']) or final is None or final >= 400
    row['responseTimeMs'] = int((time.perf_counter() - started) * 1000)
    return row
