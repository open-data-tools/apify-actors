"""Offline tests: python -m pytest -q tests"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = ROOT / 'tests' / 'fixtures'

from my_actor import gat  # noqa: E402
from my_actor.main import build_searches  # noqa: E402


def load(name):
    return json.loads((FIX / name).read_text())


def test_search_parsing():
    r = gat.parse_search(load('search.json'), 'GB')
    assert r['token'] and r['totalMin'] == 3000 and r['totalMax'] == 4000
    a = r['ads'][0]
    assert a['creativeId'] == 'CR18257458070336569345' and a['advertiserId'] == 'AR10072600183532683265'
    assert a['format'] == 'TEXT' and a['domain'] == 'hubspot.com' and a['daysShown'] == 118
    assert a['imageUrl'] == 'https://tpc.googlesyndication.com/archive/simgad/18358848667175055500'
    assert a['imageWidth'] == 348 and a['imageHeight'] == 533
    assert a['firstShown'].startswith('2026-04-14') and a['lastShown'].startswith('2026-12-22')
    assert a['adUrl'].endswith('/advertiser/AR10072600183532683265/creative/CR18257458070336569345?region=GB')
    assert [x['format'] for x in r['ads']] == ['TEXT', 'TEXT', 'VIDEO', 'IMAGE']
    assert r['ads'][1]['previewUrl'].startswith('https://displayads-formats.googleusercontent.com/')


def test_creative_details():
    d = gat.parse_creative(load('creative_eu.json'))
    assert d['advertiserName'] == 'Hubspot, Inc.' and d['format'] == 'TEXT' and d['topicId'] == 10019
    ie = d['regions'][0]
    assert ie['regionCode'] == 'IE' and ie['regionName'] == 'Ireland'
    assert ie['impressionsMin'] == 1000 and ie['impressionsMax'] == 2000
    assert ie['firstShown'] == '2026-04-14' and ie['lastShown'] == '2026-12-21'
    assert ie['impressionsByPlatform'] == [{'platform': 'GOOGLE_SEARCH', 'impressionsMin': 1000, 'impressionsMax': 2000}]
    assert d['regionCodes'] == ['IE', 'GB']
    assert d['impressionsMin'] == 1000 and d['impressionsMax'] == 2000
    assert d['targeting'] == {'demographics': {'included': True, 'excluded': False},
                              'locations': {'included': True, 'excluded': False},
                              'contextualSignals': {'included': True, 'excluded': True},
                              'customerLists': {'included': False, 'excluded': True}}
    v = gat.parse_creative(load('creative_video.json'))
    assert v['format'] == 'VIDEO' and v['variantCount'] == 2 and sorted(v['regionCodes']) == ['CA', 'US']


def test_preview_scripts():
    t = gat.parse_preview_script((FIX / 'preview_text.js').read_text())
    assert t['headline'] == 'AI-Powered Content - HubSpot AI Content Writer'
    assert t['displayUrl'] == 'www.hubspot.com/'
    assert t['description'].startswith('Get a review-ready draft')
    assert t['sitelinks'] == ['HubSpot AEO Tool', 'HubSpot AI Blog Writer', 'HubSpot Pricing', 'HubSpot Content Agent']
    assert t['businessName'] == 'HubSpot'
    assert t['description'].endswith("HubSpot's tools.")
    v = gat.parse_preview_script((FIX / 'preview_video.js').read_text())
    assert v['youtubeVideoId'] == 'f33QnO8AfvI' and v['youtubeUrl'] == 'https://www.youtube.com/watch?v=f33QnO8AfvI'


def test_suggestions_and_filters():
    s = gat.parse_suggestions(load('suggest.json'))
    assert s[1] == {'type': 'advertiser', 'name': 'Hubspot, Inc.', 'advertiserId': 'AR10072600183532683265',
                    'country': 'US', 'adsMin': 2000, 'adsMax': 3000}
    f = gat.build_filters(domain='hubspot.com', countries=['GB', 'de'], fmt='video', platform='YOUTUBE',
                          start='2026-12-01', end='2026-12-22')
    assert f == {'12': {'1': 'hubspot.com', '2': True}, '8': [2826, 2276], '4': 3, '14': [5],
                 '6': 20261201, '7': 20261222}
    assert gat.build_filters(advertiser_ids=['AR1'], platform='SEARCH') == {'13': {'1': ['AR1']}, '14': [3]}


def test_input_parsing():
    s, cr, names, bad = build_searches({
        'advertisers': ['HubSpot', 'AR10072600183532683265', 'salesforce.com'],
        'domains': ['https://www.pipedrive.com/en'],
        'startUrls': [{'url': 'https://adstransparency.google.com/advertiser/AR111111111111?region=DE&format=VIDEO'},
                      {'url': 'https://adstransparency.google.com/advertiser/AR10072600183532683265/creative/CR18257458070336569345'},
                      {'url': 'https://adstransparency.google.com/?region=anywhere&domain=zoho.com'},
                      {'url': 'https://example.com'}]})
    assert names == ['HubSpot'] and bad == ['https://example.com']
    assert cr == [('AR10072600183532683265', 'CR18257458070336569345')]
    kinds = {(x['kind'], str(x['value'])) for x in s}
    assert ('domain', 'pipedrive.com') in kinds and ('domain', 'salesforce.com') in kinds
    assert ('domain', 'zoho.com') in kinds and ('advertiser', 'AR10072600183532683265') in kinds
    ar = [x for x in s if x['value'] == 'AR111111111111'][0]
    assert ar['over'] == {'region': 'DE', 'format': 'VIDEO'}


def run_actor(inp, storage: Path, env=None, keep=False, expect_fail=False):
    if storage.exists() and not keep:
        shutil.rmtree(storage)
    ds = storage / 'datasets' / 'default'
    if keep and ds.exists():
        shutil.rmtree(ds)
    (storage / 'key_value_stores' / 'default').mkdir(parents=True, exist_ok=True)
    (storage / 'key_value_stores' / 'default' / 'INPUT.json').write_text(json.dumps(inp))
    e = dict(os.environ, CRAWLEE_STORAGE_DIR=str(storage), CRAWLEE_PURGE_ON_START='false', **(env or {}))
    p = subprocess.run([sys.executable, str(ROOT / 'tests' / 'run_mocked.py')], env=e, capture_output=True,
                       text=True, timeout=120)
    (storage / 'run.log').write_text(p.stderr)
    assert (p.returncode != 0) if expect_fail else (p.returncode == 0), p.stderr[-3000:]
    return [json.loads(x.read_text()) for x in sorted(ds.glob('*.json')) if x.name != '__metadata__.json']


def test_end_to_end(tmp_path=Path('/tmp/gat_e2e1')):
    out = run_actor({'advertisers': ['HubSpot'], 'countries': ['IE']}, tmp_path)
    ids = sorted(o['creativeId'] for o in out)
    assert len(ids) == 5 and len(set(ids)) == 5  # two pages, one duplicate removed
    by = {o['creativeId']: o for o in out}
    t = by['CR02267283316816216065']
    assert t['headline'] == 'AI-Powered Content - HubSpot AI Content Writer' and len(t['sitelinks']) == 4
    v = by['CR00056102314519298049']
    assert v['youtubeUrl'] == 'https://www.youtube.com/watch?v=f33QnO8AfvI' and v['variantCount'] == 2
    eu = by['CR18257458070336569345']
    assert eu['regions'][0]['regionCode'] == 'IE' and eu['targeting']['customerLists']['excluded'] is True
    assert eu['adUrl'].endswith('?region=IE') and list(eu.keys())[0] == 'creativeId'


def test_basic_mode_and_limits(tmp_path=Path('/tmp/gat_e2e2')):
    calls = tmp_path.parent / 'gat_calls.jsonl'
    calls.unlink(missing_ok=True)
    out = run_actor({'domains': ['hubspot.com'], 'includeDetails': False, 'includeAdText': False, 'maxAds': 3},
                    tmp_path, env={'MOCK_CALLS_FILE': str(calls)})
    assert len(out) == 3 and all('regions' not in o for o in out)
    paths = [json.loads(l)['path'] for l in calls.read_text().splitlines()]
    assert all(p.endswith('SearchCreatives') for p in paths if p != '/')


def test_monitor_retries_and_filters(tmp_path=Path('/tmp/gat_e2e3')):
    first = run_actor({'domains': ['hubspot.com'], 'onlyNewAds': True}, tmp_path, env={'MOCK_FLAKY': '1'})
    assert len(first) == 5 and all('detailsError' not in o for o in first)
    assert run_actor({'domains': ['hubspot.com'], 'onlyNewAds': True}, tmp_path, keep=True) == []
    out = run_actor({'domains': ['hubspot.com'], 'minDaysShown': 300}, tmp_path)
    assert sorted(o['daysShown'] for o in out) == [308, 1594]


def test_blocked_and_bad_input(tmp_path=Path('/tmp/gat_e2e4')):
    run_actor({'domains': ['hubspot.com']}, tmp_path, env={'MOCK_BLOCK_ALL': '1'}, expect_fail=True)
    run_actor({}, tmp_path, expect_fail=True)
    assert run_actor({'domains': ['empty.example']}, tmp_path) == []


def test_proxy_ladder_on_rate_limit():
    import asyncio

    import httpx

    import my_actor.main as m

    calls = {'n': 0}

    def handler(request):
        if request.method == 'GET':
            return httpx.Response(200, text='home')
        calls['n'] += 1
        return httpx.Response(429 if calls['n'] <= 2 else 200, text='{"1": []}')

    real = httpx.AsyncClient

    class Fake(real):
        def __init__(self, *a, **kw):
            kw.pop('proxy', None)
            kw['transport'] = httpx.MockTransport(handler)
            super().__init__(*a, **kw)

    class Cfg:
        async def new_url(self, session_id=None):
            return 'http://proxy.invalid:8000'

    async def nosleep(*_a, **_k):
        return None

    old_client, old_pause = m.httpx.AsyncClient, m.pause
    m.httpx.AsyncClient, m.pause = Fake, nosleep
    try:
        c = m.Client([('Apify Proxy', Cfg()), ('a direct connection', None)])

        async def go():
            res = await c.rpc(gat.RPC_SEARCH, {'1': 1})
            await c.close()
            return res
        assert asyncio.run(go()) == {'1': []}
        assert c.route_name == 'a direct connection' and c.rate_limited == 2
    finally:
        m.httpx.AsyncClient, m.pause = old_client, old_pause
