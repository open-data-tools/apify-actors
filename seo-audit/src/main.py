"""SEO audit Actor: on-page SEO and AI-search readiness per page. One row (and one charge) per audited page."""

from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx
from apify import Actor

from .page import parse_page
from .scoring import ai_readiness, issues_for, score
from .site import audit_site, fetch_text, guard_request, normalize_url, origin

CHARGE_EVENT = 'page-audit'
UA = ('Mozilla/5.0 (compatible; SEOAuditBot/1.0; +https://apify.com) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36')
SKIP_EXT = re.compile(r'\.(jpe?g|png|gif|webp|svg|ico|pdf|zip|gz|mp4|mp3|webm|css|js|xml|txt|json|woff2?|ttf|docx?|xlsx?)$', re.I)


async def audit_page(client: httpx.AsyncClient, url: str, site: dict) -> tuple[dict, list[str]]:
    started = time.monotonic()
    status, text, resp = await fetch_text(client, url)
    ms = int((time.monotonic() - started) * 1000)
    row: dict[str, Any] = {'url': url, 'checkedAt': datetime.now(timezone.utc).isoformat(timespec='seconds')}
    if resp is None:
        row.update({'statusCode': None, 'error': text, 'score': None, 'issues': []})
        return row, []
    ctype = resp.headers.get('content-type', '').lower()
    is_html = 'html' in ctype or (not ctype and '<html' in text[:2000].lower())
    xrobots = resp.headers.get('x-robots-tag', '').lower()
    row.update({
        'finalUrl': str(resp.url),
        'statusCode': status,
        'redirects': len(resp.history),
        'responseTimeMs': ms,
        'contentType': ctype.split(';')[0] or None,
        'isHtml': is_html,
    })
    links: list[str] = []
    if is_html and status == 200:
        facts = parse_page(text, str(resp.url))
        links = facts.pop('_internal')
        row.update(facts)
        if 'noindex' in xrobots:
            row['noindex'] = True
    issues = issues_for(row, site)
    row['score'] = score(issues)
    row['aiReadinessScore'] = ai_readiness(row, site) if is_html else None
    row['issuesCount'] = {s: sum(1 for i in issues if i['severity'] == s) for s in ('critical', 'warning', 'notice')}
    row['issues'] = issues
    row['site'] = {'origin': origin(str(resp.url)), **site}
    return row, links


async def main() -> None:
    async with Actor:
        inp: dict[str, Any] = await Actor.get_input() or {}
        raw = inp.get('startUrls') or []
        if isinstance(raw, str):
            raw = raw.splitlines()
        raw = [u.get('url', '') if isinstance(u, dict) else str(u) for u in raw]
        max_pages = max(1, min(1000, int(inp.get('maxPagesPerSite') or 1)))
        concurrency = max(1, min(20, int(inp.get('maxConcurrency') or 5)))
        timeout = max(5, min(120, int(inp.get('timeoutSecs') or 30)))

        starts: list[str] = []
        for r in raw:
            n = normalize_url(r)
            if n is None:
                if r.strip():
                    await Actor.push_data({'url': r.strip(), 'statusCode': None, 'score': None, 'issues': [],
                                           'error': 'Not a valid public http(s) address, skipped (not charged).'})
            elif n not in starts:
                starts.append(n)
        if not starts:
            await Actor.fail(status_message='No valid URLs in the input.')
            return

        stop = asyncio.Event()
        sem = asyncio.Semaphore(concurrency)
        done = {'pages': 0, 'failed': 0}
        site_cache: dict[str, asyncio.Task] = {}

        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, max_redirects=10,
                                     headers={'User-Agent': UA, 'Accept': 'text/html,*/*;q=0.8'},
                                     event_hooks={'request': [guard_request]}) as client:

            async def site_facts(url: str) -> dict:
                o = origin(url)
                if o not in site_cache:
                    site_cache[o] = asyncio.ensure_future(audit_site(client, o))
                return await site_cache[o]

            async def crawl(start: str) -> None:
                host = (urlsplit(start).hostname or '').lower().removeprefix('www.')
                queue, seen, audited = [start], {start}, 0
                while queue and audited < max_pages and not stop.is_set():
                    batch, queue = queue[:concurrency], queue[concurrency:]
                    batch = batch[:max_pages - audited]

                    async def one(u: str):
                        async with sem:
                            if stop.is_set():
                                return None
                            return await audit_page(client, u, await site_facts(u))

                    for res in await asyncio.gather(*(one(u) for u in batch)):
                        if res is None:
                            continue
                        row, links = res
                        audited += 1
                        if row.get('statusCode') is None:
                            done['failed'] += 1
                            await Actor.push_data(row)
                            continue
                        result = await Actor.push_data(row, charged_event_name=CHARGE_EVENT)
                        done['pages'] += 1
                        if getattr(result, 'event_charge_limit_reached', False):
                            Actor.log.info('Reached the maximum cost set for this run, stopping.')
                            stop.set()
                            return
                        for link in links:
                            lh = (urlsplit(link).hostname or '').lower().removeprefix('www.')
                            path = urlsplit(link).path
                            if lh == host and link not in seen and not SKIP_EXT.search(path):
                                seen.add(link)
                                queue.append(link)
                    await Actor.set_status_message(f'{done["pages"]} pages audited')

            await asyncio.gather(*(crawl(s) for s in starts))

        msg = f'Done: {done["pages"]} pages audited.'
        if done['failed']:
            msg += f' {done["failed"]} could not be loaded (not charged).'
        Actor.log.info(msg)
        await Actor.set_status_message(msg, is_terminal=True)
