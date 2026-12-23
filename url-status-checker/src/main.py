"""Bulk URL status & redirect checker Actor. One row (and one charge) per URL checked."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from apify import Actor

from .checker import DEFAULT_UA, check_url, normalize_url

CHARGE_EVENT = 'url-check'


async def main() -> None:
    async with Actor:
        inp: dict[str, Any] = await Actor.get_input() or {}
        raw = inp.get('urls') or []
        if isinstance(raw, str):
            raw = raw.splitlines()
        raw = [u.get('url', '') if isinstance(u, dict) else str(u) for u in raw]
        follow = bool(inp.get('followRedirects', True))
        max_redirects = max(1, min(30, int(inp.get('maxRedirects') or 10)))
        use_head = bool(inp.get('useHeadRequests', True))
        timeout = max(3, min(120, int(inp.get('timeoutSecs') or 20)))
        concurrency = max(1, min(100, int(inp.get('maxConcurrency') or 20)))
        ua = (inp.get('userAgent') or '').strip() or DEFAULT_UA

        urls: list[str] = []
        invalid: list[str] = []
        for r in raw:
            n = normalize_url(r)
            if n is None:
                if r.strip():
                    invalid.append(r.strip())
            elif n not in urls:
                urls.append(n)
        for bad in invalid:
            await Actor.push_data({'url': bad, 'isBroken': None,
                                   'error': 'Not a valid public http(s) address, skipped (not charged).'})
        if not urls:
            await Actor.fail(status_message='No valid URLs in the input.')
            return
        Actor.log.info(f'Checking {len(urls)} URLs (follow redirects: {follow}, HEAD first: {use_head})')

        sem = asyncio.Semaphore(concurrency)
        stop = asyncio.Event()
        counts = {'done': 0, 'broken': 0}

        async def worker(client: httpx.AsyncClient, url: str) -> None:
            async with sem:
                if stop.is_set():
                    return
                row = await check_url(client, url, follow=follow, max_redirects=max_redirects, use_head=use_head)
                if stop.is_set():
                    return
                result = await Actor.push_data(row, charged_event_name=CHARGE_EVENT)
                counts['done'] += 1
                counts['broken'] += 1 if row['isBroken'] else 0
                if getattr(result, 'event_charge_limit_reached', False):
                    Actor.log.info('Reached the maximum cost set for this run, stopping.')
                    stop.set()
                if counts['done'] % 100 == 0:
                    await Actor.set_status_message(f'{counts["done"]}/{len(urls)} URLs checked')

        limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, limits=limits,
                                     headers={'User-Agent': ua, 'Accept': '*/*'}) as client:
            await asyncio.gather(*(worker(client, u) for u in urls))

        msg = f'Done: {counts["done"]} URLs checked, {counts["broken"]} broken.'
        if invalid:
            msg += f' {len(invalid)} invalid inputs skipped.'
        if counts['done'] < len(urls):
            msg += f' {len(urls) - counts["done"]} not checked (cost limit).'
        Actor.log.info(msg)
        await Actor.set_status_message(msg, is_terminal=True)
