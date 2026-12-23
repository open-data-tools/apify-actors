"""Runs the Actor with the Transparency Center replaced by fixture responses."""
import asyncio
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = ROOT / 'tests' / 'fixtures'

import httpx  # noqa: E402
import my_actor.main as m  # noqa: E402

CALLS = os.environ.get('MOCK_CALLS_FILE')
FLAKY = int(os.environ.get('MOCK_FLAKY', '0'))
_hits: dict[str, int] = {}


def handler(request: httpx.Request) -> httpx.Response:
    url = request.url
    body = request.content.decode() if request.content else ''
    req = json.loads(parse_qs(body)['f.req'][0]) if 'f.req' in body else None
    if CALLS:
        with open(CALLS, 'a') as f:
            f.write(json.dumps({'path': url.path, 'req': req, 'xsd': request.headers.get('x-same-domain')}) + '\n')
    key = url.path + json.dumps(req, sort_keys=True)
    _hits[key] = _hits.get(key, 0) + 1
    if os.environ.get('MOCK_BLOCK_ALL'):
        return httpx.Response(429, text='quota')
    if FLAKY and _hits[key] <= FLAKY:
        return httpx.Response(503, text='busy')
    if url.host == 'adstransparency.google.com' and request.method == 'GET' and url.path == '/':
        return httpx.Response(200, text='<html></html>')
    if url.host == 'adstransparency.google.com':
        assert request.headers.get('x-same-domain') == '1'
        if url.path.endswith('SearchSuggestions'):
            return httpx.Response(200, text=(FIX / 'suggest.json').read_text())
        if url.path.endswith('SearchCreatives'):
            if req.get('3', {}).get('12', {}).get('1') == 'empty.example':
                return httpx.Response(200, text='{}')
            if req.get('4'):
                return httpx.Response(200, text=(FIX / 'search_page2.json').read_text())
            return httpx.Response(200, text=(FIX / 'search.json').read_text())
        if url.path.endswith('GetCreativeById'):
            cid = req['2']
            if cid == 'CR18257458070336569345':
                return httpx.Response(200, text=(FIX / 'creative_eu.json').read_text())
            if cid == 'CR00056102314519298049':
                return httpx.Response(200, text=(FIX / 'creative_video.json').read_text())
            return httpx.Response(200, text='{"1":{"1":"x","2":"' + cid + '","8":1,"22":{"1":"Hubspot, Inc."}}}')
    if url.host == 'displayads-formats.googleusercontent.com':
        name = 'preview_video.js' if url.params.get('creativeId') == '2' else 'preview_text.js'
        return httpx.Response(200, text=(FIX / name).read_text())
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
