"""Google Ads Transparency Scraper: ads of any advertiser or domain, with regions, impressions,
targeting and the ad text, from the public Google Ads Transparency Center."""
from __future__ import annotations

import asyncio
import hashlib
import random
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from apify import Actor

from . import gat

HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/131.0.0.0 Safari/537.36'),
    'Accept-Language': 'en-US,en;q=0.9',
    'Origin': gat.SITE,
    'Referer': gat.SITE + '/',
}
EVENT_DETAILED = 'ad-with-details'
EVENT_BASIC = 'ad'
MAX_ATTEMPTS = 6
POOL_SIZE = 6
PAGE_SIZE = 100
MONITOR_STORE = 'google-ads-transparency-monitor'


class Blocked(Exception):
    pass


async def pause(seconds: float) -> None:
    await asyncio.sleep(seconds)


def _list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        v = re.split(r'[\n,;]+', v)
    out = []
    for x in v:
        if isinstance(x, dict):
            x = x.get('url') or x.get('value') or ''
        x = str(x).strip()
        if x and x not in out:
            out.append(x)
    return out


def clean_domain(s: str) -> str:
    s = re.sub(r'^https?://', '', s.strip().lower())
    return s.split('/')[0].removeprefix('www.')


def date_window(inp: dict[str, Any], today: date) -> tuple[str | None, str | None]:
    opt = (inp.get('dateRange') or 'any').strip()
    if opt == 'custom':
        return (str(inp.get('startDate') or '')[:10] or None, str(inp.get('endDate') or '')[:10] or None)
    days = {'last-7-days': 7, 'last-30-days': 30, 'last-90-days': 90, 'last-365-days': 365}.get(opt)
    if days:
        return (today - timedelta(days=days - 1)).isoformat(), today.isoformat()
    return None, None


class Client:
    """HTTP client with a proxy ladder: the proxy from the input first, then Apify RESIDENTIAL proxy,
    then a direct connection. Google rate-limits busy shared IPs (HTTP 429), so a run that keeps
    getting 429 moves one step down the ladder instead of failing."""

    def __init__(self, routes: list[tuple[str, Any | None]]):
        self.routes = routes or [('direct', None)]
        self.route = 0
        self.clients: dict[str, httpx.AsyncClient] = {}
        self.requests = 0
        self.retries = 0
        self.rate_limited = 0
        self.pool: list[str] = []
        self.direct: httpx.AsyncClient | None = None
        self.pool_size = POOL_SIZE

    @property
    def route_name(self) -> str:
        return self.routes[self.route][0]

    async def _client(self, session: str) -> httpx.AsyncClient:
        c = self.clients.get(session)
        if c is None:
            cfg = self.routes[self.route][1]
            proxy = await cfg.new_url(session_id=session) if cfg else None
            c = httpx.AsyncClient(headers=HEADERS, timeout=30.0, follow_redirects=True, proxy=proxy)
            if session in self.clients:  # another request made it meanwhile
                await c.aclose()
                return self.clients[session]
            self.clients[session] = c
        return c

    async def _drop(self, session: str) -> None:
        c = self.clients.pop(session, None)
        if c is not None:
            await c.aclose()

    def _pick(self) -> str:
        if len(self.pool) < self.pool_size:
            sid = f's{random.randint(1, 10**9)}'
            self.pool.append(sid)
            return sid
        return random.choice(self.pool)

    async def _retire(self, session: str) -> None:
        if session in self.pool:
            self.pool.remove(session)
        await self._drop(session)

    async def _step_down(self, seen_route: int) -> bool:
        if seen_route != self.route:  # another request already moved down
            return True
        if self.route + 1 >= len(self.routes):
            return False
        self.route += 1
        for sid in list(self.pool):
            await self._retire(sid)
        Actor.log.warning(f'Google is rate-limiting this connection, switching to {self.route_name}.')
        return True

    async def _send(self, method: str, url: str, **kw: Any) -> httpx.Response:
        session = self._pick()
        last = ''
        limited_here = proxy_errors = 0
        for attempt in range(1, MAX_ATTEMPTS + 1):
            route_at = self.route
            client = await self._client(session)
            try:
                self.requests += 1
                r = await client.request(method, url, **kw)
            except httpx.HTTPError as e:
                last = f'network error {type(e).__name__}'
                if isinstance(e, httpx.ProxyError):
                    proxy_errors += 1
            else:
                if r.status_code == 200:
                    return r
                if r.status_code in (400, 404):
                    raise LookupError(f'HTTP {r.status_code}: {r.text[:200]}')
                last = f'HTTP {r.status_code}'
                if r.status_code == 429:
                    self.rate_limited += 1
                    limited_here += 1
            await self._retire(session)
            self.retries += 1
            if (limited_here >= 2 or proxy_errors >= 3) and await self._step_down(route_at):
                limited_here = proxy_errors = 0
                session = self._pick()
                await pause(1 + random.random())
                continue
            session = self._pick()
            Actor.log.info(f'Retrying ({last}, attempt {attempt}/{MAX_ATTEMPTS}, via {self.route_name}).')
            await pause(min(20, 2 ** attempt + random.random() * 2))
        raise Blocked(f'gave up after {MAX_ATTEMPTS} attempts ({last})')

    async def rpc(self, path: str, req: dict[str, Any]) -> dict[str, Any]:
        r = await self._send('POST', gat.SITE + path + '?authuser=',
                             content=urlencode({'f.req': gat.dumps(req)}),
                             headers={'Content-Type': 'application/x-www-form-urlencoded', 'X-Same-Domain': '1'})
        try:
            return r.json()
        except ValueError:
            raise LookupError('unexpected answer from the Transparency Center') from None

    async def text(self, url: str) -> str:
        """Ad previews come from Google's content servers, which do not rate-limit like the
        Transparency Center, so they go out directly and cost no proxy traffic."""
        if self.direct is None:
            self.direct = httpx.AsyncClient(headers=HEADERS, timeout=30.0, follow_redirects=True)
        last = ''
        for attempt in range(1, 4):
            try:
                self.requests += 1
                r = await self.direct.get(url)
                if r.status_code == 200:
                    return r.text
                last = f'HTTP {r.status_code}'
            except httpx.HTTPError as e:
                last = f'network error {type(e).__name__}'
            self.retries += 1
            await pause(attempt + random.random())
        return (await self._send('GET', url)).text if last.startswith(('HTTP 429', 'HTTP 403')) else ''

    async def close(self) -> None:
        if self.direct is not None:
            await self.direct.aclose()
            self.direct = None
        for c in list(self.clients.values()):
            await c.aclose()
        self.clients.clear()


async def build_routes(proxy_input: dict[str, Any] | None) -> list[tuple[str, Any | None]]:
    routes: list[tuple[str, Any | None]] = []
    if proxy_input and (proxy_input.get('useApifyProxy') or proxy_input.get('proxyUrls')):
        try:
            cfg = await Actor.create_proxy_configuration(actor_proxy_input=proxy_input)
        except Exception as e:  # noqa: BLE001
            Actor.log.warning(f'Could not set up the proxy from the input: {e}')
            cfg = None
        if cfg:
            groups = proxy_input.get('apifyProxyGroups') or []
            routes.append(('the proxy from the input' if groups or proxy_input.get('proxyUrls') else 'Apify Proxy', cfg))
        if proxy_input.get('useApifyProxy') and 'RESIDENTIAL' not in (proxy_input.get('apifyProxyGroups') or []):
            try:
                res = await Actor.create_proxy_configuration(groups=['RESIDENTIAL'])
            except Exception:  # noqa: BLE001  (not available on every plan)
                res = None
            if res:
                routes.append(('Apify residential proxy', res))
    routes.append(('a direct connection', None))
    return routes


def build_searches(inp: dict[str, Any]) -> tuple[list[dict[str, Any]], list[tuple[str, str]], list[str], list[str]]:
    """-> (searches, creativeRefs, namesToResolve, invalid). A search: {'label', 'kind', 'value', 'over'}."""
    searches: list[dict[str, Any]] = []
    creatives: list[tuple[str, str]] = []
    names: list[str] = []
    invalid: list[str] = []
    for raw in _list(inp.get('startUrls')):
        info = gat.parse_site_url(raw)
        if not info:
            invalid.append(raw)
            continue
        over = {k: info[k] for k in ('region', 'format', 'platform', 'startDate', 'endDate') if k in info}
        if info.get('creativeId') and info.get('advertiserId'):
            creatives.append((info['advertiserId'], info['creativeId']))
        elif info.get('advertiserId'):
            searches.append({'label': raw, 'kind': 'advertiser', 'value': info['advertiserId'], 'over': over})
        elif info.get('domain'):
            searches.append({'label': raw, 'kind': 'domain', 'value': clean_domain(info['domain']), 'over': over})
        else:
            invalid.append(raw)
    for a in _list(inp.get('advertisers')):
        m = gat.AR_RE.search(a)
        if m:
            searches.append({'label': a, 'kind': 'advertiser', 'value': m.group(0), 'over': {}})
        elif '.' in a and ' ' not in a.strip():
            searches.append({'label': a, 'kind': 'domain', 'value': clean_domain(a), 'over': {}})
        else:
            names.append(a)
    for d in _list(inp.get('domains')):
        searches.append({'label': d, 'kind': 'domain', 'value': clean_domain(d), 'over': {}})
    return searches, creatives, names, invalid


def order(item: dict[str, Any]) -> dict[str, Any]:
    first = ['creativeId', 'advertiserId', 'advertiserName', 'domain', 'format', 'adUrl', 'headline', 'description',
             'displayUrl', 'sitelinks', 'imageUrl', 'youtubeUrl', 'youtubeVideoId', 'videoThumbnailUrl',
             'firstShown', 'lastShown', 'daysShown', 'isActive', 'regionCodes', 'regions', 'impressionsMin',
             'impressionsMax', 'impressionsByPlatform', 'targeting', 'topicId', 'variantCount', 'variants']
    out = {k: item[k] for k in first if k in item}
    out.update({k: v for k, v in item.items() if k not in out})
    return out


async def main() -> None:
    async with Actor:
        inp: dict[str, Any] = await Actor.get_input() or {}
        searches, creative_refs, names, invalid = build_searches(inp)
        include_details = inp.get('includeDetails', True) is not False
        include_text = inp.get('includeAdText', True) is not False
        max_total = int(inp.get('maxAds') or 0)
        max_per = int(inp.get('maxAdsPerSearch') or 0)
        concurrency = max(1, min(20, int(inp.get('maxConcurrency') or 8)))
        only_new = bool(inp.get('onlyNewAds'))
        today = datetime.now(timezone.utc).date()
        start, end = date_window(inp, today)
        countries = [c.upper() for c in _list(inp.get('countries')) if c.upper() not in ('ANYWHERE', 'ALL')]
        fmt = (inp.get('format') or '').upper() or None
        fmt = None if fmt == 'ALL' else fmt
        platform = (inp.get('platform') or '').upper() or None
        platform = None if platform == 'ALL' else platform

        if invalid:
            Actor.log.warning(f'Skipped {len(invalid)} inputs that are not Ads Transparency Center URLs: {invalid[:5]}')
        if not searches and not creative_refs and not names:
            await Actor.fail(status_message='Nothing to search. Add an advertiser, a website domain or an Ads '
                                            'Transparency Center URL in the input.')
            return

        client = Client(await build_routes(inp.get('proxyConfiguration')))

        # Advertiser names -> advertiser IDs
        for name in names:
            try:
                sug = gat.parse_suggestions(await client.rpc(gat.RPC_SUGGEST, {'1': name, '2': 10, '3': 10}))
            except Exception as e:  # noqa: BLE001
                Actor.log.warning(f'Could not look up advertiser "{name}": {e}')
                continue
            advs = [s for s in sug if s['type'] == 'advertiser' and s.get('advertiserId')]
            norm = re.sub(r'[^a-z0-9]+', '', name.lower())
            exact = [a for a in advs if re.sub(r'[^a-z0-9]+', '', (a['name'] or '').lower()).startswith(norm)]
            picked = exact if (exact and inp.get('allMatchingAdvertisers', True)) else (exact or advs)[:1]
            if not picked:
                Actor.log.warning(f'No advertiser found for "{name}". Try the website domain instead.')
                continue
            Actor.log.info(f'"{name}" -> ' + ', '.join(f'{a["name"]} ({a["advertiserId"]}, {a["country"]})'
                                                      for a in picked))
            searches.append({'label': name, 'kind': 'advertiser', 'value': [a['advertiserId'] for a in picked],
                             'over': {}})

        store, monitor_key, seen_before = None, None, set()
        if only_new:
            store = await Actor.open_key_value_store(name=MONITOR_STORE)
            basis = repr(sorted(str(s['value']) for s in searches)) + repr(sorted(creative_refs)) + repr(countries)
            monitor_key = 'seen-' + (re.sub(r'[^a-zA-Z0-9-]', '', str(inp.get('monitorName') or ''))[:40]
                                     or hashlib.sha1(basis.encode()).hexdigest()[:16])
            seen_before = set(await store.get_value(monitor_key) or [])
            Actor.log.info(f'Monitor mode: {len(seen_before)} ads already seen under "{monitor_key}".')

        scraped_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        counts = {'pushed': 0, 'filtered': 0, 'old': 0, 'detailErrors': 0, 'searchErrors': 0}
        found: set[str] = set()
        stop = asyncio.Event()
        stop_reason: list[str] = []
        sem = asyncio.Semaphore(concurrency)
        lock = asyncio.Lock()
        min_days = int(inp.get('minDaysShown') or 0)

        def room() -> bool:
            return not stop.is_set() and (not max_total or counts['pushed'] < max_total)

        async def emit(item: dict[str, Any], detailed: bool) -> None:
            async with lock:
                if not room():
                    return
                res = await Actor.push_data(order(item), charged_event_name=EVENT_DETAILED if detailed else EVENT_BASIC)
                counts['pushed'] += 1
                if getattr(res, 'event_charge_limit_reached', False):
                    stop_reason.append('Reached the maximum cost you set for this run.')
                    stop.set()
                if max_total and counts['pushed'] >= max_total:
                    stop.set()
                if counts['pushed'] % 50 == 0:
                    await Actor.set_status_message(f'{counts["pushed"]} ads saved')

        async def handle(stub: dict[str, Any], source: str, region: str | None) -> None:
            async with sem:
                if not room():
                    return
                item = dict(stub)
                detailed = False
                if include_details:
                    try:
                        d = gat.parse_creative(await client.rpc(gat.RPC_CREATIVE, gat.creative_request(
                            item['advertiserId'], item['creativeId'])))
                        if d:
                            for k, v in d.items():
                                if v not in (None, [], {}) or k not in item:
                                    item[k] = v
                            detailed = True
                    except Exception as e:  # noqa: BLE001
                        item['detailsError'] = f'Could not load ad details: {e}'
                        counts['detailErrors'] += 1
                if include_text and item.get('previewUrl'):
                    try:
                        item.update({k: v for k, v in gat.parse_preview_script(
                            await client.text(item['previewUrl'])).items() if v})
                    except Exception as e:  # noqa: BLE001
                        item['adTextError'] = f'Could not load the ad preview: {e}'
                if item.get('adUrl') is None:
                    item['adUrl'] = gat.ad_url(item['advertiserId'], item['creativeId'], region)
                last = (item.get('lastShown') or '')[:10]
                item['isActive'] = bool(last) and (today - date.fromisoformat(last)).days <= 1
                if item.get('format') == 'VIDEO' and not item.get('youtubeUrl'):
                    item.setdefault('youtubeUrl', None)
                item['source'] = source
                item['scrapedAt'] = scraped_at
                if only_new:
                    item['isNew'] = True
                if min_days and (item.get('daysShown') or 0) < min_days:
                    counts['filtered'] += 1
                    return
                if inp.get('activeOnly') and not item['isActive']:
                    counts['filtered'] += 1
                    return
                await emit(item, detailed)

        tasks: list[asyncio.Task] = []

        def schedule(stub: dict[str, Any], source: str, region: str | None) -> bool:
            cid = stub['creativeId']
            if cid in found:
                return False
            found.add(cid)
            if cid in seen_before:
                counts['old'] += 1
                return False
            tasks.append(asyncio.create_task(handle(stub, source, region)))
            return True

        for adv, cr in creative_refs:
            schedule({'creativeId': cr, 'advertiserId': adv, 'adUrl': gat.ad_url(adv, cr)}, 'adUrl', None)

        for s in searches:
            if not room():
                break
            over = s['over']
            regions = [over['region']] if over.get('region') else countries
            filters = gat.build_filters(
                domain=s['value'] if s['kind'] == 'domain' else None,
                advertiser_ids=(s['value'] if isinstance(s['value'], list) else [s['value']])
                if s['kind'] == 'advertiser' else None,
                countries=regions, fmt=over.get('format') or fmt, platform=over.get('platform') or platform,
                start=over.get('startDate') or start, end=over.get('endDate') or end)
            region = regions[0] if len(regions) == 1 else None
            token, per, pages, total = None, 0, 0, None
            Actor.log.info(f'Searching: {s["label"]}')
            while room():
                try:
                    res = gat.parse_search(await client.rpc(gat.RPC_SEARCH, gat.search_request(filters, PAGE_SIZE, token)),
                                           region)
                except Exception as e:  # noqa: BLE001
                    counts['searchErrors'] += 1
                    Actor.log.warning(f'Search "{s["label"]}" stopped on page {pages + 1}: {e}')
                    break
                pages += 1
                if pages == 1:
                    total = (res['totalMin'], res['totalMax'])
                for stub in res['ads']:
                    if max_per and per >= max_per:
                        break
                    if schedule(stub, s['label'], region):
                        per += 1
                token = res['token']
                if not token or not res['ads'] or (max_per and per >= max_per):
                    break
                if max_total and len(tasks) >= max_total * 2:
                    break
                await pause(0.3 + random.random() * 0.4)
            rng = f' (Google reports about {total[0]}-{total[1]} ads)' if total and total[0] else ''
            Actor.log.info(f'"{s["label"]}": {per} new ads on {pages} pages{rng}.')

        if tasks:
            await asyncio.gather(*tasks)
        await client.close()

        if only_new and store is not None and monitor_key:
            await store.set_value(monitor_key, list(seen_before | found)[-300_000:])

        msg = f'Done: {counts["pushed"]} ads saved'
        extra = []
        if counts['old']:
            extra.append(f'{counts["old"]} already seen in earlier runs skipped')
        if counts['filtered']:
            extra.append(f'{counts["filtered"]} did not match your filters')
        if counts['detailErrors']:
            extra.append(f'{counts["detailErrors"]} saved without details')
        if counts['searchErrors']:
            extra.append(f'{counts["searchErrors"]} searches stopped early')
        if extra:
            msg += ' (' + '; '.join(extra) + ')'
        msg += '.' + (' ' + stop_reason[0] if stop_reason else '')
        Actor.log.info(msg + f' Requests: {client.requests}, retries: {client.retries}.')
        if counts['pushed'] == 0 and counts['searchErrors'] and not found:
            await Actor.fail(status_message='Google did not return results (blocked or unavailable). Try again later.')
            return
        await Actor.set_status_message(msg, is_terminal=True)
