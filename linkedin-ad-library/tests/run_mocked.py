"""Runs the Actor with linkedin.com replaced by fixture pages (no network)."""
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = ROOT / 'tests' / 'fixtures'

import httpx  # noqa: E402
import my_actor.main as m  # noqa: E402

DETAILS = {
    '1744269966': 'detail_image_thought_leader.html',
    '1677135864': 'detail_video.html',
    '1741987636': 'detail_carousel.html',
    '1682213254': 'detail_document.html',
}
CALLS = os.environ.get('MOCK_CALLS_FILE')
FLAKY = int(os.environ.get('MOCK_FLAKY', '0'))
_hits: dict[str, int] = {}


def handler(request: httpx.Request) -> httpx.Response:
    url = request.url
    if CALLS:
        with open(CALLS, 'a') as f:
            f.write(json.dumps({'path': url.path, 'query': dict(url.params)}) + '\n')
    key = str(url)
    _hits[key] = _hits.get(key, 0) + 1
    if FLAKY and _hits[key] <= FLAKY:
        return httpx.Response(999, text='blocked')
    if os.environ.get('MOCK_BLOCK_ALL'):
        return httpx.Response(429, text='slow down')
    if url.path == '/ad-library/search':
        if url.params.get('keyword') == 'nothing':
            return httpx.Response(200, text=(FIX / 'search_empty.html').read_text())
        return httpx.Response(200, text=(FIX / 'search_page1.html').read_text())
    if url.path == '/ad-library/searchPaginationFragment':
        assert url.params.get('paginationToken') == '1663332854-1797000000000'
        return httpx.Response(200, text=(FIX / 'search_page2.html').read_text())
    if url.path.startswith('/ad-library/detail/'):
        aid = url.path.rsplit('/', 1)[-1]
        if aid in DETAILS:
            text = (FIX / DETAILS[aid]).read_text()
            if os.environ.get('MOCK_NO_DOCUMENT_DETAIL') and aid == '1682213254':
                return httpx.Response(404, text='gone')
            return httpx.Response(200, text=text)
        return httpx.Response(404, text='not found')
    return httpx.Response(404, text='unexpected')


_Real = httpx.AsyncClient


class MockClient(_Real):
    def __init__(self, *a, **kw):
        kw.pop('proxy', None)
        kw['transport'] = httpx.MockTransport(handler)
        super().__init__(*a, **kw)


async def _nosleep(*_a, **_k):
    return None

m.httpx.AsyncClient = MockClient
m.pause = _nosleep
asyncio.run(m.main())
