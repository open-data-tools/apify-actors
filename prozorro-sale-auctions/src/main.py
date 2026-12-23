"""Prozorro.Sale auctions Actor.

Reads the official open data API of Prozorro.Sale (Ukraine's state e-auction system).
Two modes:
  * search: walks records modified in the chosen period, filters them and saves clean items;
  * details: fetches specific auctions by their ID or prozorro.sale link.
Optional Telegram / webhook alerts for the saved auctions (best with "Only new since last run").
Source: https://prozorro.sale/opendata/ (free to reuse, including commercially, with attribution).
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from apify import Actor

from . import alerts
from .transform import OPEN_STATUSES, matches, transform

API_BASE = 'https://procedure.prozorro.sale/api'
PAGE_LIMIT = 100  # maximum the API allows
SEEN_KEY = 'SEEN_AUCTION_IDS'
CHARGE_EVENT = 'auction'
USER_AGENT = 'Apify-Actor prozorro-sale-auctions/0.2 (+https://apify.com)'
AUCTION_ID_RE = re.compile(r'\b([A-Z]{2,4}\d{3}-UA-\d{8}-\d{5})\b')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}')


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def _parse_dt(s: str) -> datetime:
    # API values look like 2026-12-20T06:41:01.487000Z
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def _list(inp: dict[str, Any], key: str) -> list[str]:
    value = inp.get(key) or []
    if isinstance(value, str):
        value = re.split(r'[,\n]', value)
    return [str(v).strip() for v in value if str(v).strip()]


def _num(inp: dict[str, Any], key: str) -> float | None:
    v = inp.get(key)
    if v is None or v == '':
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ValueError(f'Input "{key}" must be a number, got {v!r}') from None


def _date(inp: dict[str, Any], key: str) -> str | None:
    v = inp.get(key)
    if not isinstance(v, str) or not v.strip():
        return None
    v = v.strip()
    if not DATE_RE.match(v):
        raise ValueError(f'Input "{key}" must be a date like 2027-01-31, got {v!r}')
    return v[:10]


async def get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any] | None = None) -> Any:
    """GET with retries. Returns parsed JSON, or None for 404."""
    for attempt in range(5):
        try:
            resp = await client.get(url, params=params)
        except httpx.TransportError as e:
            Actor.log.warning(f'Network error ({type(e).__name__}), retry {attempt + 1}/5')
            await asyncio.sleep(2 ** attempt)
            continue
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 404:
            return None
        if resp.status_code in (429, 500, 502, 503, 504):
            Actor.log.warning(f'API returned {resp.status_code}, retry {attempt + 1}/5')
            await asyncio.sleep(2 ** attempt)
            continue
        raise RuntimeError(f'API returned HTTP {resp.status_code}: {resp.text[:200]}')
    raise RuntimeError('API kept failing after 5 attempts')


async def fetch_page(client: httpx.AsyncClient, since: str) -> list[dict[str, Any]]:
    data = await get_json(client, f'{API_BASE}/search/byDateModified/{since}', {'limit': PAGE_LIMIT})
    if data is None:
        return []
    if not isinstance(data, list):
        raise RuntimeError(f'Unexpected API response type: {type(data).__name__}')
    return data


async def fetch_auction(client: httpx.AsyncClient, auction_id: str) -> dict[str, Any] | None:
    data = await get_json(client, f'{API_BASE}/search/byAuctionId/{auction_id}')
    if isinstance(data, list):
        data = data[0] if data else None
    return data if isinstance(data, dict) else None


def parse_auction_ids(values: list[str]) -> tuple[list[str], list[str]]:
    """Accept bare IDs or prozorro.sale links. Returns (ids, rejected inputs)."""
    ids: list[str] = []
    bad: list[str] = []
    for v in values:
        m = AUCTION_ID_RE.search(v.upper())
        if m:
            if m.group(1) not in ids:
                ids.append(m.group(1))
        else:
            bad.append(v)
    return ids, bad


async def main() -> None:
    async with Actor:
        inp: dict[str, Any] = await Actor.get_input() or {}
        try:
            auction_ids, bad_ids = parse_auction_ids(_list(inp, 'auctionIds'))
            categories = _list(inp, 'categories')
            only_open: bool = inp.get('onlyOpen', True)
            statuses = list(OPEN_STATUSES) if only_open else _list(inp, 'statuses')
            filters = dict(
                categories=categories,
                statuses=statuses,
                regions=_list(inp, 'regions'),
                keywords=_list(inp, 'keywords'),
                keywords_mode='all' if inp.get('keywordsMode') == 'all' else 'any',
                exclude_keywords=_list(inp, 'excludeKeywords'),
                classification_codes=_list(inp, 'classificationCodes'),
                organizer_codes=_list(inp, 'organizerCodes'),
                auction_date_from=_date(inp, 'auctionDateFrom'),
                auction_date_to=_date(inp, 'auctionDateTo'),
                min_price=_num(inp, 'minPrice'),
                max_price=_num(inp, 'maxPrice'),
                min_area_sqm=_num(inp, 'minAreaSqm'),
                max_area_sqm=_num(inp, 'maxAreaSqm'),
                min_area_ha=_num(inp, 'minAreaHa'),
                max_area_ha=_num(inp, 'maxAreaHa'),
            )
        except ValueError as e:
            await Actor.fail(status_message=str(e))
            return
        days_back: int = max(1, min(365, int(inp.get('daysBack') or 7)))
        only_new: bool = bool(inp.get('onlyNew', False))
        max_items: int = int(inp.get('maxItems') or 100)
        max_scanned: int = int(inp.get('maxScanned') or 20000)
        include_docs: bool = inp.get('includeDocuments', True)
        tg_token: str = (inp.get('telegramBotToken') or '').strip()
        tg_chat: str = str(inp.get('telegramChatId') or '').strip()
        webhook_url: str = (inp.get('webhookUrl') or '').strip()
        if webhook_url and not webhook_url.lower().startswith(('https://', 'http://')):
            await Actor.fail(status_message='Webhook URL must start with https:// or http://')
            return
        if bool(tg_token) != bool(tg_chat):
            Actor.log.warning('Telegram alerts need both a bot token and a chat ID; alerts are off for this run.')
            tg_token = tg_chat = ''
        if bad_ids:
            Actor.log.warning(f'Skipped {len(bad_ids)} "Auction IDs" values that are not Prozorro.Sale auction IDs or links: {bad_ids[:5]}')

        store = await Actor.open_key_value_store()
        # dict keeps insertion order, so the oldest ids are dropped first when trimming
        seen: dict[str, None] = dict.fromkeys((await store.get_value(SEEN_KEY)) or []) if only_new else {}

        saved = scanned = 0
        saved_items: list[dict[str, Any]] = []
        stop = False

        async def save(item: dict[str, Any]) -> None:
            nonlocal saved, stop
            result = await Actor.push_data(item, charged_event_name=CHARGE_EVENT)
            saved += 1
            saved_items.append(item)
            if only_new:
                seen[item.get('auctionId') or item.get('procedureId')] = None
            if getattr(result, 'event_charge_limit_reached', False):
                Actor.log.info('Reached the maximum cost set for this run, stopping.')
                stop = True

        headers = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}
        async with httpx.AsyncClient(timeout=60, headers=headers) as client:
            if auction_ids:
                Actor.log.info(f'Details mode: fetching {len(auction_ids)} auctions by ID (search filters are not applied).')
                missing: list[str] = []
                for aid in auction_ids:
                    if stop:
                        break
                    raw = await fetch_auction(client, aid)
                    scanned += 1
                    if not raw:
                        missing.append(aid)
                        continue
                    item = transform(raw, include_documents=include_docs)
                    if only_new and item.get('auctionId') in seen:
                        continue
                    await save(item)
                if missing:
                    Actor.log.warning(f'Not found on Prozorro.Sale: {", ".join(missing[:20])}')
            else:
                since = _iso(datetime.now(timezone.utc) - timedelta(days=days_back))
                Actor.log.info(
                    f'Scanning records modified since {since}; categories={categories or "all"}, '
                    f'statuses={statuses or "all"}, maxItems={max_items}'
                )
                processed_ids: set[str] = set()
                while not stop and saved < max_items and scanned < max_scanned:
                    page = await fetch_page(client, since)
                    if not page:
                        break
                    for raw in page:
                        pid = raw.get('_id')
                        if not pid or pid in processed_ids:
                            continue
                        processed_ids.add(pid)
                        scanned += 1
                        item = transform(raw, include_documents=include_docs)
                        if not matches(item, **filters):
                            continue
                        if only_new and (item.get('auctionId') or pid) in seen:
                            continue
                        await save(item)
                        if stop or saved >= max_items:
                            break

                    last_modified = page[-1].get('dateModified')
                    if not last_modified:
                        break
                    next_since = _iso(_parse_dt(last_modified))
                    if next_since == since:
                        # Whole page shares one timestamp; step 1 ms forward as the API docs advise.
                        next_since = _iso(_parse_dt(last_modified) + timedelta(milliseconds=1))
                    since = next_since
                    if len(page) < PAGE_LIMIT:
                        break
                    await Actor.set_status_message(f'Scanned {scanned} records, saved {saved} auctions')

        if only_new and saved_items:
            # Keep the memory bounded: last 50k ids.
            await store.set_value(SEEN_KEY, list(seen)[-50000:])

        alert_note = ''
        if saved_items and (tg_token or webhook_url):
            dataset_id = Actor.configuration.default_dataset_id
            dataset_url = f'https://console.apify.com/storage/datasets/{dataset_id}' if dataset_id else None
            async with httpx.AsyncClient(timeout=30) as alert_client:
                if tg_token:
                    n = await alerts.send_telegram(alert_client, tg_token, tg_chat, saved_items, dataset_url)
                    alert_note += f' Telegram messages sent: {n}.'
                if webhook_url:
                    ok = await alerts.send_webhook(alert_client, webhook_url, saved_items, {
                        'actorRunId': Actor.configuration.actor_run_id,
                        'datasetId': dataset_id,
                        'source': 'Prozorro.Sale open data (prozorro.sale)',
                    })
                    alert_note += ' Webhook delivered.' if ok else ' Webhook failed, see log.'

        if auction_ids:
            msg = f'Done: fetched {saved} of {len(auction_ids)} requested auctions.{alert_note}'
        else:
            msg = f'Done: scanned {scanned} records, saved {saved} auctions.{alert_note}'
        Actor.log.info(msg)
        await Actor.set_status_message(msg, is_terminal=True)
