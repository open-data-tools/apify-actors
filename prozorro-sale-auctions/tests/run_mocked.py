"""Helper for tests: runs the Actor with the Prozorro.Sale API replaced by fixture data."""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import httpx  # noqa: E402
import test_actor as t  # noqa: E402
import src.main as m  # noqa: E402


CALLS = os.environ.get('MOCK_CALLS_FILE')


def record(request: httpx.Request) -> None:
    if CALLS:
        with open(CALLS, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'host': request.url.host, 'path': request.url.path,
                                'body': json.loads(request.content or b'null')}, ensure_ascii=False) + '\n')


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == 'api.telegram.org':
        record(request)
        if os.environ.get('MOCK_TELEGRAM_FAIL'):
            return httpx.Response(401, json={'ok': False, 'description': 'Unauthorized'})
        return httpx.Response(200, json={'ok': True})
    if request.url.host == 'hooks.example.com':
        record(request)
        return httpx.Response(200, json={'ok': True})
    if '/byAuctionId/' in request.url.path:
        aid = request.url.path.rsplit('/', 1)[-1]
        found = [r for r in t.ALL if r['auctionId'] == aid]
        return httpx.Response(200, json=found[0]) if found else httpx.Response(404, json={'message': 'not found'})
    since = request.url.path.rsplit('/', 1)[-1]
    limit = int(request.url.params.get('limit', 100))
    s = datetime.fromisoformat(since.replace('Z', '+00:00'))
    page = [r for r in t.ALL if datetime.fromisoformat(r['dateModified'].replace('Z', '+00:00')) >= s][:limit]
    return httpx.Response(200, json=page)


_Real = httpx.AsyncClient


class MockClient(_Real):
    def __init__(self, *a, **kw):
        kw['transport'] = httpx.MockTransport(handler)
        super().__init__(*a, **kw)


class FrozenDT(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)


m.httpx.AsyncClient = MockClient
m.datetime = FrozenDT
asyncio.run(m.main())
