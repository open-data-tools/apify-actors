"""Offline tests: python -m pytest -q tests   (the web is faked, no network used)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.site import blocks_root, normalize_url, parse_robots  # noqa: E402


def test_helpers():
    p = parse_robots('User-agent: *\nDisallow: /private\n\nUser-agent: GPTBot\nDisallow: /\n# c\nUser-agent: ClaudeBot\nUser-agent: CCBot\nDisallow: /\nAllow: /\n')
    assert blocks_root(p, 'GPTBot') and not blocks_root(p, 'Googlebot')
    assert not blocks_root(p, 'ClaudeBot')  # Allow: / wins
    for bad in ('http://127.0.0.1/', 'localhost', 'http://10.0.0.5', 'ftp://a.example', 'http://printer.local/'):
        assert normalize_url(bad) is None
    assert normalize_url('good.example') == 'https://good.example/'


def run_actor(inp: dict, storage: Path):
    if storage.exists():
        shutil.rmtree(storage)
    kv = storage / 'key_value_stores' / 'default'
    kv.mkdir(parents=True)
    (kv / 'INPUT.json').write_text(json.dumps(inp))
    env = dict(os.environ, CRAWLEE_STORAGE_DIR=str(storage), CRAWLEE_PURGE_ON_START='false')
    proc = subprocess.run([sys.executable, str(ROOT / 'tests' / 'run_mocked.py')], env=env,
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-3000:]
    rows = [json.loads(p.read_text()) for p in sorted((storage / 'datasets' / 'default').glob('0*.json'))]
    return rows, json.loads((storage / 'requests.json').read_text()), proc.stdout + proc.stderr


def codes(row):
    return {i['code'] for i in row['issues']}


def test_single_pages():
    rows, reqs, _ = run_actor({'startUrls': ['good.example', 'https://bad.example/', 'https://blocked.example/',
                                             'https://good.example/old', 'https://evil.example/', 'https://dead.example/',
                                             'http://192.168.1.1/']}, Path('/tmp/seo_1'))
    by = {r['url']: r for r in rows}
    g = by['https://good.example/']
    assert g['statusCode'] == 200 and g['titleLength'] == len('Handmade Oak Tables and Chairs | Good Shop')
    assert g['h1'] == ['Oak furniture'] and g['h1Count'] == 1 and g['hreflang'] == ['de']
    assert g['structuredDataTypes'] == ['Organization', 'Product'] and g['invalidJsonLd'] == 0
    assert 400 <= g['wordCount'] < 420, g['wordCount']  # script text not counted
    assert g['imagesMissingAlt'] == 0 and g['imageCount'] == 2  # alt="" counts as present (decorative)
    assert g['internalLinks'] == 2 and g['externalLinks'] == 1  # /about#team folded into /about
    assert g['site']['llmsTxt'] and g['site']['sitemapFound'] and g['site']['aiBotsBlocked'] == ['GPTBot', 'CCBot']
    assert codes(g) == {'ai-bots-blocked'} and g['score'] == 97 and g['aiReadinessScore'] == 90
    b = by['https://bad.example/']
    assert b['noindex'] and {'noindex', 'title-missing', 'description-missing', 'h1-multiple', 'invalid-json-ld',
                             'mixed-content', 'viewport-missing', 'lang-missing', 'sitemap-missing', 'robots-missing',
                             'llms-txt-missing', 'img-alt-missing', 'thin-content'} <= codes(b)
    assert b['score'] == 0 and b['site']['robotsTxt'] is False
    assert 'robots-blocks-all' in codes(by['https://blocked.example/'])
    o = by['https://good.example/old']
    assert o['redirects'] == 2 and o['finalUrl'] == 'https://good.example/' and 'redirect-chain' in codes(o)
    assert by['https://evil.example/']['statusCode'] is None and 'non-public' in by['https://evil.example/']['error']
    assert by['https://dead.example/']['error'] == 'DNS error: domain not found'
    assert 'skipped' in by['http://192.168.1.1/']['error']
    assert not any('169.254' in u or '192.168' in u for u in reqs)
    # robots/llms/sitemap fetched once per site even with two good.example pages
    assert sum(1 for u in reqs if u == 'https://good.example/robots.txt') == 1


def test_crawl():
    rows, reqs, _ = run_actor({'startUrls': ['https://good.example/'], 'maxPagesPerSite': 10}, Path('/tmp/seo_2'))
    urls = [r['url'] for r in rows]
    assert sorted(urls) == ['https://good.example/', 'https://good.example/about', 'https://good.example/contact']
    assert not any(u.endswith('.pdf') or 'other.example' in u for u in reqs)
    rows, _, _ = run_actor({'startUrls': ['https://good.example/'], 'maxPagesPerSite': 2}, Path('/tmp/seo_3'))
    assert len(rows) == 2


def test_no_valid_input():
    storage = Path('/tmp/seo_4')
    if storage.exists():
        shutil.rmtree(storage)
    kv = storage / 'key_value_stores' / 'default'
    kv.mkdir(parents=True)
    (kv / 'INPUT.json').write_text(json.dumps({'startUrls': ['localhost']}))
    env = dict(os.environ, CRAWLEE_STORAGE_DIR=str(storage), CRAWLEE_PURGE_ON_START='false')
    proc = subprocess.run([sys.executable, str(ROOT / 'tests' / 'run_mocked.py')], env=env,
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode != 0
