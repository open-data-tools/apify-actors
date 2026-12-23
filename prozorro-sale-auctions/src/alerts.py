"""Optional notifications for new auctions: Telegram bot messages and a JSON webhook.

Alerts never fail the run: errors are logged and the data stays in the dataset.
Secrets (bot token) are never logged.
"""

from __future__ import annotations

import asyncio
import html
import logging
from typing import Any

import httpx
from apify import Actor

TELEGRAM_API = 'https://api.telegram.org/bot{token}/sendMessage'
MAX_TELEGRAM_MESSAGES = 25  # one message per lot, then one summary message

# httpx logs full request URLs at INFO level, and the Telegram URL contains the bot token.
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)


def _money(v: float | None) -> str:
    if v is None:
        return '-'
    return f'{v:,.0f}'.replace(',', ' ')


def telegram_text(item: dict[str, Any]) -> str:
    """Short HTML message for one auction (Telegram parse_mode=HTML)."""
    e = html.escape
    title = item.get('title') or item.get('auctionId') or ''
    if len(title) > 300:
        title = title[:297] + '...'
    lines = [f'<b>{e(title)}</b>']
    price = _money(item.get('startPrice'))
    period = item.get('pricePeriod')
    price_line = f'Start price: {price} {e(item.get("currency") or "UAH")}'
    if period:
        price_line += f' per {e(period)}'
    lines.append(price_line)
    where = ', '.join(x for x in (item.get('locality'), item.get('region')) if x)
    if where:
        lines.append(f'Where: {e(where)}')
    area = []
    if item.get('areaSqm'):
        area.append(f'{item["areaSqm"]:g} sq m')
    if item.get('areaHa'):
        area.append(f'{item["areaHa"]:g} ha')
    if area:
        lines.append('Area: ' + ', '.join(area))
    lines.append(f'Type: {e(item.get("categoryTitle") or "")}, {e(item.get("statusTitle") or "")}')
    if item.get('tenderEndDate'):
        lines.append(f'Bids until: {e(item["tenderEndDate"][:16].replace("T", " "))} UTC')
    if item.get('url'):
        lines.append(f'<a href="{e(item["url"], quote=True)}">Open on Prozorro.Sale</a>')
    return '\n'.join(lines)


async def send_telegram(client: httpx.AsyncClient, token: str, chat_id: str, items: list[dict[str, Any]],
                        dataset_url: str | None) -> int:
    """Send up to MAX_TELEGRAM_MESSAGES lot messages plus a summary. Returns messages sent."""
    url = TELEGRAM_API.format(token=token)
    sent = 0

    async def post(text_: str) -> bool:
        for attempt in range(3):
            try:
                r = await client.post(url, json={'chat_id': chat_id, 'text': text_, 'parse_mode': 'HTML',
                                                 'disable_web_page_preview': True})
            except httpx.TransportError as exc:
                Actor.log.warning(f'Telegram network error ({type(exc).__name__}), retry {attempt + 1}/3')
                await asyncio.sleep(2 ** attempt)
                continue
            if r.status_code == 200:
                return True
            if r.status_code == 429:
                retry = 3
                try:
                    retry = int(r.json().get('parameters', {}).get('retry_after', 3))
                except Exception:  # noqa: BLE001
                    pass
                await asyncio.sleep(min(retry, 30))
                continue
            try:
                desc = r.json().get('description', '')
            except Exception:  # noqa: BLE001
                desc = ''
            Actor.log.warning(f'Telegram refused the message: HTTP {r.status_code} {desc[:200]}')
            return False
        return False

    for item in items[:MAX_TELEGRAM_MESSAGES]:
        if not await post(telegram_text(item)):
            break
        sent += 1
        await asyncio.sleep(0.1)
    rest = len(items) - min(len(items), MAX_TELEGRAM_MESSAGES)
    if rest > 0 and sent == MAX_TELEGRAM_MESSAGES:
        summary = f'And {rest} more new auctions.'
        if dataset_url:
            summary += f' <a href="{html.escape(dataset_url, quote=True)}">See all results</a>'
        if await post(summary):
            sent += 1
    return sent


async def send_webhook(client: httpx.AsyncClient, url: str, items: list[dict[str, Any]], run_info: dict[str, Any]) -> bool:
    payload = {**run_info, 'count': len(items), 'auctions': items}
    for attempt in range(3):
        try:
            r = await client.post(url, json=payload)
        except httpx.TransportError as exc:
            Actor.log.warning(f'Webhook network error ({type(exc).__name__}), retry {attempt + 1}/3')
            await asyncio.sleep(2 ** attempt)
            continue
        if 200 <= r.status_code < 300:
            return True
        if r.status_code >= 500 or r.status_code == 429:
            await asyncio.sleep(2 ** attempt)
            continue
        Actor.log.warning(f'Webhook returned HTTP {r.status_code}')
        return False
    return False
