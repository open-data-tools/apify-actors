"""Offline tests: python -m pytest -q tests"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = ROOT / 'tests' / 'fixtures'

from my_actor.parse import (parse_detail, parse_impressions, parse_percent, parse_run_dates,  # noqa: E402
                            parse_search, strip_tracking, format_from_label)
from my_actor.main import build_targets  # noqa: E402

TODAY = date(2026, 12, 22)


def detail(name: str, aid: str = '1') -> dict:
    return parse_detail((FIX / name).read_text(), aid, today=TODAY)


def test_helpers():
    assert parse_impressions('< 1k') == (0, 1000)
    assert parse_impressions('1k-5k') == (1000, 5000)
    assert parse_impressions('200k-500k') == (200000, 500000)
    assert parse_impressions('1M-5M') == (1_000_000, 5_000_000)
    assert parse_impressions('> 10M') == (10_000_000, None)
    assert parse_percent('92%') == 92.0 and parse_percent('<1%') == 0.5
    assert parse_run_dates('Ran from Dec 20, 2026 to Dec 22, 2026')[:2] == (date(2026, 12, 20), date(2026, 12, 22))
    s, e, ongoing = parse_run_dates('Ran from Nov 3, 2026 to present')
    assert s == date(2026, 11, 3) and e is None and ongoing
    assert strip_tracking('https://x.com/a?utm_source=li&trk=ad_library_foo') == 'https://x.com/a?utm_source=li'
    assert format_from_label('Single Image Ad') == 'SINGLE_IMAGE'
    assert format_from_label('Brand New Ad') == 'BRAND_NEW'


def test_thought_leader_image_ad():
    d = detail('detail_image_thought_leader.html', '1744269966')
    assert d['format'] == 'SINGLE_IMAGE' and d['formatLabel'] == 'Single Image Ad'
    assert d['isThoughtLeaderAd'] and d['member']['name'] == 'Abhijit Mitra'
    assert d['member']['headline'] == 'Chief Executive Officer at Outreach'
    assert d['member']['profileUrl'] == 'https://www.linkedin.com/in/mitrasaab'
    assert d['advertiserName'] == 'Outreach' and d['advertiserId'] == '3559595'
    assert d['paidBy'] == 'Outreach Corporation'
    assert d['body'].startswith("I'll admit a bias here. I think Outreach customers")
    assert d['hashtags'] == ['Sales'] and d['mentions'][0]['name'] == 'Outreach'
    assert d['clickUrl'] == 'https://lnkd.in/edqPHYhS' and d['clickDomain'] == 'lnkd.in'
    assert d['startDate'] == '2026-12-20' and d['endDate'] == '2026-12-22' and d['daysRunning'] == 3
    assert d['isActive'] is True
    assert d['impressions'] == '< 1k' and d['impressionsMax'] == 1000
    assert d['impressionsByCountry'] == [{'country': 'United Kingdom', 'share': '100%', 'sharePercent': 100.0,
                                          'estimatedImpressionsMin': 0, 'estimatedImpressionsMax': 1000}]
    t = d['targeting']
    assert t['language'] == ['English']
    assert t['location'][:2] == ['Italy', 'Sweden'] and len(t['location']) == 14
    assert t['parametersUsed']['company'] == {'label': 'Company', 'targeted': False, 'excluded': True}
    assert t['parametersUsed']['member_interests_and_traits']['targeted'] is True


def test_video_ad():
    d = detail('detail_video.html')
    assert d['format'] == 'VIDEO' and d['advertiserLogo']
    assert d['video']['url'].endswith('mp4-720p-30fp-crf28/0/1797801839764?e=1')
    assert len(d['video']['sources']) == 2 and d['video']['posterUrl']
    assert d['headline'] == 'Try it Now' and d['ctas'] == ['Learn more']
    assert d['clickUrl'] == 'https://www.nvidia.com/en-us/lp/spark/?ncid=pa-dis-link'
    assert d['impressionsMin'] == 200000 and d['impressionsMax'] == 500000
    assert [c['sharePercent'] for c in d['impressionsByCountry']] == [92.0, 7.0, 0.5]
    assert d['impressionsByCountry'][0]['estimatedImpressionsMin'] == 184000
    assert d['isActive'] is False and d['daysRunning'] == 53
    assert d['targeting']['location'] == ['United States', 'South Africa', 'Türkiye']


def test_carousel_and_document():
    c = detail('detail_carousel.html')
    assert c['format'] == 'CAROUSEL' and len(c['carouselCards']) == 2
    assert c['carouselCards'][1] == {'title': 'Copilot für Teams',
                                     'imageUrl': 'https://media.licdn.com/dms/image/v2/D5610AQEl/image-pad_1200_1200/0/1797096368364?e=1',
                                     'clickUrl': 'https://www.microsoft.com/copilot/business'}
    assert c['paidBy'] == 'Vnc Communications, Inc.'
    d = detail('detail_document.html')
    assert d['format'] == 'DOCUMENT'
    assert d['document']['title'] == 'Connecting the World in 2027' and d['document']['pageCount'] == 11
    assert len(d['document']['coverImageUrls']) == 2
    assert d['endDate'] is None and d['isActive'] and d['daysRunning'] == 50


def test_search_parsing():
    r = parse_search((FIX / 'search_page1.html').read_text())
    assert [a['adId'] for a in r['ads']] == ['1744269966', '1677135864']
    assert r['token'] == '1663332854-1797000000000' and r['isLastPage'] is False
    assert r['ads'][0]['isThoughtLeaderAd'] and r['ads'][1]['format'] == 'VIDEO'
    r2 = parse_search((FIX / 'search_page2.html').read_text())
    assert r2['isLastPage'] and [a['adId'] for a in r2['ads']] == ['1741987636', '1677135864']
    assert parse_search((FIX / 'search_empty.html').read_text())['noResults']


def test_build_targets():
    s, d, bad = build_targets({
        'startUrls': [{'url': 'https://www.linkedin.com/ad-library/search?accountOwner=nvidia&countries=US&dateOption=last-30-days&trk=x'},
                      {'url': 'https://www.linkedin.com/ad-library/detail/1744269966'},
                      {'url': 'https://www.linkedin.com/company/hubspot/'},
                      {'url': 'https://example.com/x'}],
        'companies': ['1441', 'Salesforce'], 'keywords': ['ai'], 'countries': ['de', 'FR'],
        'dateRange': 'custom-date-range', 'startDate': '2026-11-01', 'endDate': '2026-11-30'})
    assert d == ['1744269966'] and bad == ['https://example.com/x']
    params = [x['params'] for x in s]
    assert {'accountOwner': 'nvidia', 'countries': 'US', 'dateOption': 'last-30-days'} in params
    assert {'accountOwner': 'hubspot', 'countries': 'DE,FR', 'dateOption': 'custom-date-range',
            'startdate': '2026-11-01', 'enddate': '2026-11-30'} in params
    assert any(p.get('companyIds') == '1441' and p.get('keyword') == 'ai' for p in params)
    assert any(p.get('accountOwner') == 'Salesforce' and p.get('keyword') == 'ai' for p in params)


def run_actor(inp: dict, storage: Path, env: dict | None = None, keep: bool = False,
              expect_fail: bool = False) -> list[dict]:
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
    if expect_fail:
        assert p.returncode != 0
    else:
        assert p.returncode == 0, p.stderr[-3000:]
    files = sorted(x for x in ds.glob('*.json') if x.name != '__metadata__.json')
    return [json.loads(x.read_text()) for x in files]


def test_end_to_end_search_with_details(tmp_path=Path('/tmp/li_e2e1')):
    out = run_actor({'companies': ['Outreach'], 'countries': ['GB']}, tmp_path)
    ids = sorted(o['adId'] for o in out)
    assert ids == ['1677135864', '1741987636', '1744269966'], ids  # page 1 + page 2, duplicate removed
    by = {o['adId']: o for o in out}
    assert by['1744269966']['paidBy'] == 'Outreach Corporation' and by['1744269966']['source'] == 'Outreach'
    assert by['1677135864']['impressionsMin'] == 200000
    assert list(out[0].keys())[0] == 'adId'


def test_end_to_end_basic_mode_and_limits(tmp_path=Path('/tmp/li_e2e2')):
    calls = tmp_path.parent / 'li_calls.jsonl'
    calls.unlink(missing_ok=True)
    out = run_actor({'keywords': ['software'], 'includeDetails': False, 'maxAds': 2}, tmp_path,
                    env={'MOCK_CALLS_FILE': str(calls)})
    assert len(out) == 2 and all('paidBy' not in o for o in out)
    assert not any('/detail/' in json.loads(l)['path'] for l in calls.read_text().splitlines())


def test_end_to_end_filters_and_detail_urls(tmp_path=Path('/tmp/li_e2e3')):
    out = run_actor({'startUrls': [{'url': 'https://www.linkedin.com/ad-library/detail/1682213254'},
                                   {'url': 'https://www.linkedin.com/ad-library/detail/1677135864'}],
                     'formats': ['DOCUMENT']}, tmp_path)
    assert [o['adId'] for o in out] == ['1682213254']
    out = run_actor({'keywords': ['software'], 'minImpressions': 100000}, tmp_path)
    assert [o['adId'] for o in out] == ['1677135864']


def test_monitor_only_new(tmp_path=Path('/tmp/li_e2e4')):
    first = run_actor({'keywords': ['software'], 'onlyNewAds': True}, tmp_path)
    assert len(first) == 3 and all(o['isNew'] for o in first)
    second = run_actor({'keywords': ['software'], 'onlyNewAds': True}, tmp_path, keep=True)
    assert second == []


def test_retries_and_missing_details(tmp_path=Path('/tmp/li_e2e5')):
    out = run_actor({'keywords': ['software']}, tmp_path, env={'MOCK_FLAKY': '2'})
    assert len(out) == 3 and all('detailsError' not in o for o in out)
    out = run_actor({'startUrls': [{'url': 'https://www.linkedin.com/ad-library/detail/999'}]}, tmp_path)
    assert out[0]['detailsError'] == 'The ad page no longer exists.'


def test_blocked_and_bad_input(tmp_path=Path('/tmp/li_e2e6')):
    run_actor({'keywords': ['software']}, tmp_path, env={'MOCK_BLOCK_ALL': '1'}, expect_fail=True)
    run_actor({}, tmp_path, expect_fail=True)
    assert run_actor({'keywords': ['nothing']}, tmp_path) == []


def test_headline_description_cta_without_dates():
    d = detail('detail_headline_cta.html')
    assert d['headline'] == 'Start with the test' and d['description'] == 'Sell more with agents'
    assert d['ctas'] == ['Learn more'] and d['clickUrl'] is None
    assert d['startDate'] is None and d['isActive'] is None and d['impressions'] is None
    assert d['paidBy'] == 'HubSpot, Inc.' and d['advertiserId'] == '68529'


def test_search_card_never_links_to_itself():
    r = parse_search((FIX / 'search_page1.html').read_text())
    assert r['ads'][0]['clickUrl'] is None
