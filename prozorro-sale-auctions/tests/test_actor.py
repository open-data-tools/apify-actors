"""Offline tests. Run from the project root:  python -m pytest -q tests  (or python tests/test_actor.py)

The real API host is mocked with httpx.MockTransport so the whole Actor runs end to end
(input -> API paging -> transform -> filters -> dataset) without network access.
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = ROOT / 'tests' / 'fixtures'
REAL = json.loads((FIX / 'real_record_SPE001-UA-20261220-97612.json').read_text(encoding='utf-8'))[0]

from src.transform import transform, category_of, region_en, parse_area  # noqa: E402


def test_transform_real_record():
    it = transform(REAL)
    assert it['auctionId'] == 'SPE001-UA-20261220-97612'
    assert it['url'] == 'https://prozorro.sale/auction/SPE001-UA-20261220-97612/'
    assert it['category'] == 'smallPrivatization'
    assert it['status'] == 'active_tendering'
    assert it['startPriceUah'] == 737300.0
    assert it['guarantee'] == 147460.0
    assert it['region'] == 'Sumy'
    assert it['locality'] == 'УЛЯНІВКА'
    assert it['areaSqm'] == 199.6
    assert it['latitude'] == 50.9759081
    assert it['sellerEdrpou'] == '42769539'
    assert it['classificationEn'] == 'Administrative office property'
    assert len(it['photos']) == 2 and len(it['documents']) == 2
    dumped = json.dumps(it, ensure_ascii=False)
    # No personal data or bank accounts in output
    for banned in ('REDACTED', '+380', '@example.com', 'UA4482017', 'contactPoint', 'bankAccounts'):
        assert banned not in dumped, banned


def test_helpers():
    assert category_of('landRental-english') == 'landRental'
    assert category_of('dgf-english') == 'bankAssets'
    assert category_of('somethingNew-dutch') == 'other'
    assert region_en('Київська область') == 'Kyiv Oblast'
    assert region_en('м. Київ') == 'Kyiv'
    assert region_en('Івано-Франківська область') == 'Ivano-Frankivsk'
    assert parse_area('Земельна ділянка площею 2,5 га') == (None, 2.5)
    assert parse_area('нежитлове приміщення 1 250,4 кв.м') == (1250.4, None)


BASE = datetime(2026, 12, 20, 6, 41, 1, 487000, tzinfo=timezone.utc)


def synthetic(i: int) -> dict:
    """Synthetic record (NOT a real auction) based on the real one's shape."""
    r = copy.deepcopy(REAL)
    r['_id'] = f'synthetic{i:06d}'
    r['auctionId'] = f'SYNTHETIC-{i:06d}'
    r['dateModified'] = (BASE + timedelta(seconds=i)).strftime('%Y-%m-%dT%H:%M:%S.%f') + 'Z'
    kind = i % 4
    if kind == 1:  # land lease in Lviv oblast, area in itemProps
        r['sellingMethod'] = 'landRental-english'
        r['title'] = {'uk_UA': 'Право оренди земельної ділянки (synthetic)'}
        r['description'] = {'uk_UA': 'Земельна ділянка сільськогосподарського призначення (synthetic)'}
        r['items'][0]['address']['region'] = {'uk_UA': 'Львівська область'}
        r['items'][0]['itemProps'] = {'landArea': 12.3456, 'cadastralNumber': '4600000000:00:000:0000'}
        r['value'] = {'amount': 45000.0, 'currency': 'UAH', 'valueAddedTaxIncluded': False}
    elif kind == 2:  # finished sale with contract
        r['status'] = 'complete'
        r['contracts'] = [{'value': {'amount': 990000.0, 'currency': 'UAH'}}]
    elif kind == 3:  # bank asset, Kyiv city, expensive
        r['sellingMethod'] = 'dgf-english'
        r['items'][0]['address']['region'] = {'uk_UA': 'м. Київ'}
        r['value'] = {'amount': 25_000_000.0, 'currency': 'UAH', 'valueAddedTaxIncluded': True}
    if kind == 2:  # winners: organizations on even ids, masked sole proprietors on odd ids
        if i % 8 == 2:
            buyer = {'identifier': {'scheme': 'UA-EDR', 'id': '12345678', 'legalName': {'uk_UA': 'ТОВ "СИНТЕТИЧНА ФІРМА"'}}}
        else:
            buyer = {'identifier': {'scheme': 'UA-IPN-FOP', 'id': '***** *****', 'legalName': {'uk_UA': '***** *****'}},
                     'contactPoint': {'telephone': '***** *****'}}
        r['contracts'][0]['buyers'] = [buyer]
        r['contracts'][0]['dateSigned'] = '2026-12-19T10:00:00.000000Z'
    if i % 10 == 9:  # freshly published municipal premises lease, still in rectification
        r['status'] = 'active_rectification'
        r['sellingMethod'] = 'legitimatePropertyLease-english'
        r['valuePeriod'] = 'month'
        r['leaseDuration'] = 'P5Y'
        r['title'] = {'uk_UA': 'Оренда нежитлового приміщення (synthetic)'}
        r['description'] = {'uk_UA': 'Нежитлове приміщення першого поверху (synthetic)'}
        r['items'][0]['reProps'] = {'itemPropsType': 'realEstate', 'totalObjectArea': 48.5, 'usableArea': 40.0}
        r['items'][0]['classification'] = {'scheme': 'CAV', 'id': '04000000-8', 'description': {'en_US': 'Real Estate'}}
        r['value'] = {'amount': 2425.0, 'currency': 'UAH', 'valueAddedTaxIncluded': False}
        r['rectificationPeriod'] = {'startDate': '2026-12-20T06:00:00.000000Z', 'endDate': '2026-12-23T15:00:00.000000Z'}
        r['auctionPeriod'] = {'startDate': '2027-01-20T09:00:00.000000Z'}
        r['contracts'] = []
    return r


ALL = [REAL] + [synthetic(i) for i in range(1, 160)]  # 160 records -> 2 API pages
ALL.sort(key=lambda r: r['dateModified'])




def run_actor(inp: dict, storage: Path, extra_env: dict | None = None, keep_storage: bool = False,
              expect_fail: bool = False) -> list[dict]:
    """Run the Actor in a fresh process (the SDK keeps global state) with the API mocked."""
    import subprocess
    if storage.exists() and not keep_storage:
        shutil.rmtree(storage)
    ds_dir = storage / 'datasets' / 'default'
    if keep_storage and ds_dir.exists():
        shutil.rmtree(ds_dir)  # new run, new dataset; the key-value store (memory) stays
    (storage / 'key_value_stores' / 'default').mkdir(parents=True, exist_ok=True)
    (storage / 'key_value_stores' / 'default' / 'INPUT.json').write_text(json.dumps(inp))
    env = dict(os.environ, CRAWLEE_STORAGE_DIR=str(storage), CRAWLEE_PURGE_ON_START='false', **(extra_env or {}))
    proc = subprocess.run([sys.executable, str(ROOT / 'tests' / 'run_mocked.py')],
                          env=env, capture_output=True, text=True, timeout=120)
    if expect_fail:
        assert proc.returncode != 0, 'run should fail'
    else:
        assert proc.returncode == 0, proc.stderr[-2000:]
    (storage / 'run.log').write_text(proc.stderr)
    ds = storage / 'datasets' / 'default'
    files = sorted(p for p in ds.glob('*.json') if p.name != '__metadata__.json')
    return [json.loads(p.read_text(encoding='utf-8')) for p in files]


def test_end_to_end_default_input(tmp_path=Path('/tmp/pz_e2e_1')):
    out = run_actor({}, tmp_path)
    # default: only open lots (rectification + tendering), maxItems 100
    assert out and all(o['status'] in ('active_tendering', 'active_rectification') for o in out)
    assert any(o['status'] == 'active_rectification' for o in out), 'freshly published lots must be included'
    assert all(o['openForBids'] for o in out)
    assert len(out) == len({o['auctionId'] for o in out}) == 100
    log = (tmp_path / 'run.log').read_text()
    assert 'Scanned 100 records' in log, 'should page through the API (second page needed)'


def test_end_to_end_filters(tmp_path=Path('/tmp/pz_e2e_2')):
    out = run_actor({'categories': ['landRental'], 'regions': ['Lviv'], 'maxItems': 1000}, tmp_path)
    assert out and all(o['category'] == 'landRental' and o['region'] == 'Lviv' for o in out)
    assert all(o['areaHa'] == 12.3456 for o in out)
    out2 = run_actor({'onlyOpen': False, 'statuses': ['complete'], 'maxItems': 5}, Path('/tmp/pz_e2e_3'))
    assert len(out2) == 5 and all(o['finalPrice'] == 990000.0 for o in out2)
    out3 = run_actor({'minPrice': 1_000_000, 'regions': ['Київ'], 'maxItems': 1000}, Path('/tmp/pz_e2e_4'))
    assert out3 and all(o['startPrice'] >= 1_000_000 and o['region'] == 'Kyiv' for o in out3)


def test_transform_new_fields():
    lease = transform(next(r for r in ALL if r['auctionId'] == 'SYNTHETIC-000009'))
    assert lease['category'] == 'legitimatePropertyLease' and lease['status'] == 'active_rectification'
    assert lease['areaSqm'] == 48.5 and lease['usableAreaSqm'] == 40.0 and lease['areaSource'] == 'structured'
    assert lease['pricePeriod'] == 'month' and lease['leaseDuration'] == 'P5Y'
    assert lease['pricePerSqm'] == 50.0 and lease['auctionType'] == 'english'
    assert lease['rectificationEndDate'].startswith('2026-12-23') and lease['openForBids'] is True
    org = transform(next(r for r in ALL if r['auctionId'] == 'SYNTHETIC-000002'))
    assert org['winnerType'] == 'organization' and org['winnerEdrpou'] == '12345678'
    assert org['winnerName'] == 'ТОВ "СИНТЕТИЧНА ФІРМА"' and org['contractDate'].startswith('2026-12-19')
    assert org['priceChangePercent'] == round((990000 - 737300) / 737300 * 100, 2)
    fop = transform(next(r for r in ALL if r['auctionId'] == 'SYNTHETIC-000006'))
    assert fop['winnerType'] == 'individual' and fop['winnerName'] is None and fop['winnerEdrpou'] is None
    assert '*****' not in json.dumps(fop, ensure_ascii=False)
    land = transform(next(r for r in ALL if r['auctionId'] == 'SYNTHETIC-000001'))
    assert land['areaHa'] == 12.3456 and land['pricePerHa'] == round(45000 / 12.3456, 2)
    assert land['cadastralNumbers'] == ['4600000000:00:000:0000']


def test_scrub_personal_data():
    from src.transform import scrub
    real = ('ознайомитись з об\u2019єктом можна в робочі дні з 08-30 до 17-00 год., контактна особа Єфимчук Дар\u2019я \u2013 '
            'телефон: 0676212535.\r\nЗВЕРТАЄМО УВАГУ! Рішення від 29.07.2026 №4710')
    out = scrub(real)
    assert 'Єфимчук' not in out and '0676212535' not in out
    assert 'з 08-30 до 17-00' in out and '29.07.2026' in out and '№4710' in out
    assert scrub('тел. +38 (044) 123-45-67, e-mail: test.person@ukr.net') == 'тел. [phone removed], e-mail: [e-mail removed]'
    assert scrub('площею 1 250,4 кв.м, кадастровий 4600000000:00:000:0000') == 'площею 1 250,4 кв.м, кадастровий 4600000000:00:000:0000'


def test_matches_new_filters():
    from src.transform import matches
    base = dict(categories=[], statuses=[], regions=[], keywords=[], min_price=None, max_price=None)
    it = transform(REAL)
    b = {k: v for k, v in base.items() if k != 'keywords'}
    assert matches(it, **b, keywords=['склад', 'гараж'], keywords_mode='all')
    assert not matches(it, **b, keywords=['склад', 'земельна'], keywords_mode='all')
    assert matches(it, **b, keywords=['склад', 'земельна'], keywords_mode='any')
    assert not matches(it, **base, exclude_keywords=['гараж'])
    assert matches(it, **base, classification_codes=['04000000-8'])
    assert matches(it, **base, classification_codes=['0423'])
    assert not matches(it, **base, classification_codes=['06000000-2'])
    assert matches(it, **base, organizer_codes=['42769539'])
    assert not matches(it, **base, organizer_codes=['00032945'])
    assert matches(it, **base, auction_date_from='2027-01-11', auction_date_to='2027-01-11')
    assert not matches(it, **base, auction_date_from='2027-01-12')
    assert matches(it, **base, min_area_sqm=150, max_area_sqm=250)
    assert not matches(it, **base, min_area_ha=1)


def test_end_to_end_details_mode(tmp_path=Path('/tmp/pz_e2e_5')):
    ids = ['https://prozorro.sale/auction/SPE001-UA-20261220-97612/', 'SYNTHETIC-000002', 'SPE001-UA-20990101-00000', 'not-an-id']
    out = run_actor({'auctionIds': ids}, tmp_path)
    # SYNTHETIC ids do not match the real ID pattern, so only the real one (and a missing one) are requested
    assert [o['auctionId'] for o in out] == ['SPE001-UA-20261220-97612']
    log = (tmp_path / 'run.log').read_text()
    assert 'Not found on Prozorro.Sale: SPE001-UA-20990101-00000' in log
    assert 'not-an-id' in log


def test_end_to_end_alerts(tmp_path=Path('/tmp/pz_e2e_6')):
    calls = tmp_path.parent / 'pz_calls_6.jsonl'
    calls.unlink(missing_ok=True)
    token = '123456:SECRET-TOKEN-abc'
    out = run_actor({'categories': ['legitimatePropertyLease'], 'maxItems': 30, 'telegramBotToken': token,
                     'telegramChatId': '42', 'webhookUrl': 'https://hooks.example.com/prozorro'}, tmp_path,
                    extra_env={'MOCK_CALLS_FILE': str(calls)})
    assert len(out) == 16 and all(o['category'] == 'legitimatePropertyLease' for o in out)
    rows = [json.loads(line) for line in calls.read_text(encoding='utf-8').splitlines()]
    tg = [r for r in rows if r['host'] == 'api.telegram.org']
    hook = [r for r in rows if r['host'] == 'hooks.example.com']
    assert len(tg) == 16 and all(r['body']['chat_id'] == '42' for r in tg)
    assert 'Start price: 2 425 UAH per month' in tg[0]['body']['text']
    assert len(hook) == 1 and hook[0]['body']['count'] == 16 and len(hook[0]['body']['auctions']) == 16
    log = (tmp_path / 'run.log').read_text()
    assert token not in log and 'SECRET-TOKEN' not in log, 'bot token must never be logged'
    assert 'Telegram messages sent: 16' in log


def test_end_to_end_only_new(tmp_path=Path('/tmp/pz_e2e_7')):
    first = run_actor({'onlyNew': True, 'maxItems': 10}, tmp_path)
    assert len(first) == 10
    second = run_actor({'onlyNew': True, 'maxItems': 10}, tmp_path, keep_storage=True)
    assert len(second) == 10 and not ({o['auctionId'] for o in first} & {o['auctionId'] for o in second})


def test_bad_input_fails_cleanly(tmp_path=Path('/tmp/pz_e2e_8')):
    out = run_actor({'auctionDateFrom': 'next week'}, tmp_path, expect_fail=True)
    assert out == []


if __name__ == '__main__':
    test_transform_real_record(); test_helpers()
    test_transform_new_fields(); test_scrub_personal_data(); test_matches_new_filters()
    test_end_to_end_default_input(); test_end_to_end_filters()
    test_end_to_end_details_mode(); test_end_to_end_alerts(); test_end_to_end_only_new(); test_bad_input_fails_cleanly()
    print('ALL TESTS PASSED')
