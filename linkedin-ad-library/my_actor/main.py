"""LinkedIn Ad Library Scraper: every ad format, full details, impressions, targeting, monitor mode."""
from __future__ import annotations

import asyncio
import hashlib
import random
import re
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx
from apify import Actor

from .parse import BASE, DETAIL_RE, parse_detail, parse_search

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/131.0.0.0 Safari/537.36')
HEADERS = {
    'User-Agent': UA,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}
SEARCH_PARAMS = ('accountOwner', 'payer', 'keyword', 'companyIds', 'countries', 'dateOption', 'startdate', 'enddate')
DATE_OPTIONS = ('last-30-days', 'current-month', 'current-year', 'last-year', 'custom-date-range')
FORMATS = ('SINGLE_IMAGE', 'VIDEO', 'CAROUSEL', 'DOCUMENT', 'TEXT', 'MESSAGE', 'CONVERSATION', 'SPOTLIGHT',
           'FOLLOWER', 'JOB', 'EVENT', 'ARTICLE', 'NEWSLETTER')
EVENT_DETAILED = 'ad-with-details'
EVENT_BASIC = 'ad'
MAX_ATTEMPTS = 6
MONITOR_STORE = 'linkedin-ad-library-monitor'


class Blocked(Exception):
    pass


async def pause(seconds: float) -> None:
    """All waits between requests go through here (tests replace it)."""
    await asyncio.sleep(seconds)


# ---------------------------------------------------------------- input -> searches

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


def search_url(params: dict[str, str]) -> str:
    return f'{BASE}/ad-library/search?' + urlencode({k: v for k, v in params.items() if v})


def date_params(inp: dict[str, Any]) -> dict[str, str]:
    opt = (inp.get('dateRange') or 'any').strip()
    if opt in ('', 'any', 'all'):
        return {}
    if opt == 'custom-date-range' or opt == 'custom':
        p = {'dateOption': 'custom-date-range'}
        if inp.get('startDate'):
            p['startdate'] = str(inp['startDate'])[:10]
        if inp.get('endDate'):
            p['enddate'] = str(inp['endDate'])[:10]
        return p
    return {'dateOption': opt} if opt in DATE_OPTIONS else {}


def company_params(value: str) -> dict[str, str]:
    """'1441' / 'Google' / 'https://www.linkedin.com/company/google/' -> search params."""
    v = value.strip()
    m = re.search(r'linkedin\.com/(?:company|showcase)/([^/?#]+)', v)
    if m:
        v = m.group(1)
    if v.isdigit():
        return {'companyIds': v}
    return {'accountOwner': v.replace('-', ' ') if m else v}


def build_targets(inp: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Returns (searches, detailIds, invalidInputs). A search is {'label', 'params'}."""
    countries = ','.join(c.strip().upper() for c in _list(inp.get('countries')) if c.strip().upper() != 'ALL')
    dates = date_params(inp)
    common = {**({'countries': countries} if countries else {}), **dates}
    searches: list[dict[str, Any]] = []
    details: list[str] = []
    invalid: list[str] = []

    for raw in _list(inp.get('startUrls')):
        m = DETAIL_RE.search(raw)
        if m:
            details.append(m.group(1))
            continue
        try:
            p = urlsplit(raw if '://' in raw else 'https://' + raw)
        except ValueError:
            invalid.append(raw)
            continue
        host = (p.hostname or '').lower()
        if not host.endswith('linkedin.com'):
            invalid.append(raw)
            continue
        if p.path.startswith('/ad-library/search'):
            q = {k: v for k, v in parse_qsl(p.query) if k in SEARCH_PARAMS and v}
            searches.append({'label': raw, 'params': q})
        elif re.match(r'^/(company|showcase)/', p.path):
            searches.append({'label': raw, 'params': {**company_params(raw), **common}})
        else:
            invalid.append(raw)

    keywords = _list(inp.get('keywords'))
    companies = _list(inp.get('companies'))
    payers = _list(inp.get('payers'))
    if companies:
        for c in companies:
            base = {**company_params(c), **common}
            if keywords:
                for k in keywords:
                    searches.append({'label': f'{c} / {k}', 'params': {**base, 'keyword': k}})
            else:
                searches.append({'label': c, 'params': base})
    elif keywords:
        for k in keywords:
            searches.append({'label': k, 'params': {'keyword': k, **common}})
    for pay in payers:
        searches.append({'label': f'paid by {pay}', 'params': {'payer': pay, **common}})

    # Same search twice is pointless
    uniq, seen = [], set()
    for s in searches:
        key = tuple(sorted(s['params'].items()))
        if key not in seen:
            seen.add(key)
            uniq.append(s)
    return uniq, list(dict.fromkeys(details)), invalid


# ---------------------------------------------------------------- HTTP with retries and proxy rotation

class Fetcher:
    def __init__(self, proxy_cfg: Any | None, timeout: float = 30.0):
        self.proxy_cfg = proxy_cfg
        self.timeout = timeout
        self.clients: dict[str, httpx.AsyncClient] = {}
        self.requests = 0
        self.retries = 0

    async def _client(self, session: str) -> httpx.AsyncClient:
        c = self.clients.get(session)
        if c is None:
            proxy = await self.proxy_cfg.new_url(session_id=session) if self.proxy_cfg else None
            c = httpx.AsyncClient(headers=HEADERS, timeout=self.timeout, follow_redirects=True,
                                  proxy=proxy, http2=False)
            self.clients[session] = c
        return c

    async def drop(self, session: str) -> None:
        c = self.clients.pop(session, None)
        if c is not None:
            await c.aclose()

    async def get(self, url: str) -> str:
        session = f's{random.randint(1, 10**9)}'
        last = ''
        for attempt in range(1, MAX_ATTEMPTS + 1):
            client = await self._client(session)
            try:
                self.requests += 1
                r = await client.get(url)
            except httpx.HTTPError as e:
                last = f'network error {type(e).__name__}'
                await self.drop(session)
                session = f's{random.randint(1, 10**9)}'
                self.retries += 1
                await pause(min(30, 1.5 ** attempt + random.random()))
                continue
            final = str(r.url)
            if r.status_code == 200 and '/authwall' not in final and '/login' not in final \
                    and '/checkpoint/' not in final:
                return r.text
            if r.status_code == 404:
                raise LookupError('not found')
            last = f'HTTP {r.status_code}' + (' (sign-in wall)' if r.status_code == 200 else '')
            await self.drop(session)
            session = f's{random.randint(1, 10**9)}'
            self.retries += 1
            await pause(min(45, 2 ** attempt + random.random() * 2))
        raise Blocked(f'gave up after {MAX_ATTEMPTS} attempts ({last})')

    async def close(self) -> None:
        for c in list(self.clients.values()):
            await c.aclose()
        self.clients.clear()


# ---------------------------------------------------------------- filters

def passes(item: dict[str, Any], inp: dict[str, Any], detailed: bool) -> bool:
    formats = [f.upper() for f in _list(inp.get('formats'))]
    if formats and (item.get('format') or '') not in formats:
        return False
    if detailed:
        if inp.get('activeOnly') and not item.get('isActive'):
            return False
        mi = inp.get('minImpressions')
        if mi:
            hi = item.get('impressionsMax')
            lo = item.get('impressionsMin')
            best = hi if hi is not None else lo
            if best is None or best < int(mi):
                return False
    if inp.get('thoughtLeaderOnly') and not item.get('isThoughtLeaderAd'):
        return False
    return True


def order_fields(item: dict[str, Any]) -> dict[str, Any]:
    first = ['adId', 'adUrl', 'format', 'formatLabel', 'advertiserName', 'advertiserId', 'advertiserUrl',
             'advertiserType', 'advertiserLogo', 'paidBy', 'isThoughtLeaderAd', 'member', 'headline', 'description',
             'body', 'ctas', 'clickUrl', 'clickDomain', 'imageUrls', 'video', 'document', 'carouselCards',
             'startDate', 'endDate', 'daysRunning', 'isActive', 'impressions', 'impressionsMin', 'impressionsMax',
             'impressionsByCountry', 'targeting', 'hashtags', 'mentions', 'bodyLinks']
    out = {k: item.get(k) for k in first if k in item}
    for k, v in item.items():
        if k not in out:
            out[k] = v
    return out


# ---------------------------------------------------------------- main

async def main() -> None:
    async with Actor:
        inp: dict[str, Any] = await Actor.get_input() or {}
        searches, detail_ids, invalid = build_targets(inp)
        include_details = inp.get('includeDetails', True) is not False
        max_total = int(inp.get('maxAds') or 0)
        max_per_search = int(inp.get('maxAdsPerSearch') or 0)
        concurrency = max(1, min(20, int(inp.get('maxConcurrency') or 5)))
        only_new = bool(inp.get('onlyNewAds'))

        if invalid:
            Actor.log.warning(f'Skipped {len(invalid)} inputs that are not LinkedIn Ad Library, ad or company '
                              f'URLs: {invalid[:5]}')
        if not searches and not detail_ids:
            await Actor.fail(status_message='Nothing to search. Add a company, a keyword, a payer or an Ad Library '
                                            'URL in the input.')
            return

        proxy_input = inp.get('proxyConfiguration')
        proxy_cfg = await Actor.create_proxy_configuration(actor_proxy_input=proxy_input) if proxy_input else None
        fetcher = Fetcher(proxy_cfg)

        monitor_key = None
        seen_before: set[str] = set()
        store = None
        if only_new:
            store = await Actor.open_key_value_store(name=MONITOR_STORE)
            basis = repr(sorted((tuple(sorted(s['params'].items())) for s in searches))) + repr(sorted(detail_ids))
            monitor_key = 'seen-' + (re.sub(r'[^a-zA-Z0-9-]', '', str(inp.get('monitorName') or ''))[:40]
                                     or hashlib.sha1(basis.encode()).hexdigest()[:16])
            seen_before = set(await store.get_value(monitor_key) or [])
            Actor.log.info(f'Monitor mode: {len(seen_before)} ads already seen under "{monitor_key}".')

        today = date.today()
        scraped_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        found_ids: set[str] = set()
        counts = {'pushed': 0, 'filtered': 0, 'old': 0, 'detailErrors': 0, 'searchErrors': 0}
        stop = asyncio.Event()
        stop_reason: list[str] = []
        sem = asyncio.Semaphore(concurrency)
        push_lock = asyncio.Lock()

        def room() -> bool:
            return not stop.is_set() and (not max_total or counts['pushed'] < max_total)

        async def emit(item: dict[str, Any], detailed: bool) -> None:
            async with push_lock:
                if not room():
                    return
                res = await Actor.push_data(order_fields(item),
                                            charged_event_name=EVENT_DETAILED if detailed else EVENT_BASIC)
                counts['pushed'] += 1
                if getattr(res, 'event_charge_limit_reached', False):
                    stop_reason.append('Reached the maximum cost you set for this run.')
                    stop.set()
                if max_total and counts['pushed'] >= max_total:
                    stop.set()
                if counts['pushed'] % 25 == 0:
                    await Actor.set_status_message(f'{counts["pushed"]} ads saved')

        async def handle(stub: dict[str, Any], source: str) -> None:
            async with sem:
                if not room():
                    return
                item = dict(stub)
                detailed = False
                if include_details:
                    try:
                        html = await fetcher.get(stub['adUrl'])
                        d = parse_detail(html, stub['adId'], today=today)
                        if d:
                            # keep anything the card had that the detail page lacks
                            for k, v in d.items():
                                if v not in (None, [], {}) or k not in item:
                                    item[k] = v
                            detailed = True
                        else:
                            item['detailsError'] = 'The ad page had no ad details (it may have been removed).'
                    except LookupError:
                        item['detailsError'] = 'The ad page no longer exists.'
                    except Exception as e:  # noqa: BLE001 - one bad ad never stops the run
                        item['detailsError'] = f'Could not load the ad page: {e}'
                    if not detailed:
                        counts['detailErrors'] += 1
                item['source'] = source
                item['scrapedAt'] = scraped_at
                if only_new:
                    item['isNew'] = True
                if not passes(item, inp, detailed):
                    counts['filtered'] += 1
                    return
                await emit(item, detailed)

        tasks: list[asyncio.Task] = []

        def schedule(stub: dict[str, Any], source: str) -> bool:
            aid = stub['adId']
            if aid in found_ids:
                return False
            found_ids.add(aid)
            if aid in seen_before:
                counts['old'] += 1
                return False
            tasks.append(asyncio.create_task(handle(stub, source)))
            return True

        for aid in detail_ids:
            schedule({'adId': aid, 'adUrl': f'{BASE}/ad-library/detail/{aid}'}, 'adUrl')

        for s in searches:
            if not room():
                break
            label, params = s['label'], s['params']
            Actor.log.info(f'Searching: {label}')
            page_url = search_url(params)
            per = 0
            pages = 0
            while page_url and room():
                try:
                    html = await fetcher.get(page_url)
                except Exception as e:  # noqa: BLE001
                    counts['searchErrors'] += 1
                    Actor.log.warning(f'Search "{label}" stopped on page {pages + 1}: {e}')
                    break
                pages += 1
                res = parse_search(html)
                if pages == 1 and res['noResults']:
                    Actor.log.info(f'No ads found for "{label}".')
                for stub in res['ads']:
                    if max_per_search and per >= max_per_search:
                        break
                    if schedule(stub, label):
                        per += 1
                if (max_per_search and per >= max_per_search) or res['isLastPage'] or not res['token']:
                    break
                if max_total and len(tasks) >= max_total * 3:
                    break  # plenty queued; filters rarely drop more than that
                page_url = (f'{BASE}/ad-library/searchPaginationFragment?'
                            + urlencode({**{k: v for k, v in params.items() if v},
                                         'paginationToken': res['token']}))
                await pause(0.4 + random.random() * 0.6)
            Actor.log.info(f'"{label}": {per} new ads found on {pages} pages.')

        if tasks:
            await asyncio.gather(*tasks)
        await fetcher.close()

        if only_new and store is not None and monitor_key:
            keep = list(seen_before | found_ids)[-200_000:]
            await store.set_value(monitor_key, keep)

        msg = f'Done: {counts["pushed"]} ads saved'
        extras = []
        if counts['old']:
            extras.append(f'{counts["old"]} already seen in earlier runs skipped')
        if counts['filtered']:
            extras.append(f'{counts["filtered"]} did not match your filters')
        if counts['detailErrors']:
            extras.append(f'{counts["detailErrors"]} saved without details')
        if counts['searchErrors']:
            extras.append(f'{counts["searchErrors"]} searches stopped early')
        if extras:
            msg += ' (' + '; '.join(extras) + ')'
        msg += '.'
        if stop_reason:
            msg += ' ' + stop_reason[0]
        Actor.log.info(msg + f' HTTP requests: {fetcher.requests}, retries: {fetcher.retries}.')
        if counts['pushed'] == 0 and counts['searchErrors'] and not found_ids:
            await Actor.fail(status_message='LinkedIn did not return any results (blocked or unavailable). '
                                            'Try again later or use a different proxy group.')
            return
        await Actor.set_status_message(msg, is_terminal=True)
