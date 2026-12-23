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

from src.checker import is_public_host, normalize_url  # noqa: E402


def test_normalize_and_ssrf_guard():
    assert normalize_url('example.com') == 'https://example.com'
    assert normalize_url('http://a.b/c?d=1') == 'http://a.b/c?d=1'
    for bad in ('', 'ftp://x.org', 'localhost', 'http://localhost:8080', 'http://127.0.0.1', 'http://10.0.0.5/',
                'http://169.254.169.254/', 'http://[::1]/', 'http://intranet/', 'not a url'):
        assert normalize_url(bad) is None, bad
    assert is_public_host('8.8.8.8') and not is_public_host('192.168.1.1')


def run_actor(inp: dict, storage: Path) -> tuple[dict, str, list]:
    if storage.exists():
        shutil.rmtree(storage)
    (storage / 'key_value_stores' / 'default').mkdir(parents=True)
    (storage / 'key_value_stores' / 'default' / 'INPUT.json').write_text(json.dumps(inp))
    env = dict(os.environ, CRAWLEE_STORAGE_DIR=str(storage), CRAWLEE_PURGE_ON_START='false')
    proc = subprocess.run([sys.executable, str(ROOT / 'tests' / 'run_mocked.py')], env=env,
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    ds = storage / 'datasets' / 'default'
    rows = [json.loads(p.read_text()) for p in sorted(ds.glob('*.json')) if p.name != '__metadata__.json']
    reqs = json.loads((storage / 'requests.json').read_text())
    return {r['url']: r for r in rows}, proc.stdout + proc.stderr, reqs


URLS = ['ok.example', 'http://old.example', 'https://gone.example/x', 'https://nohead.example/file.pdf',
        'https://loop.example/a', 'https://chain.example/0', 'https://evil.example/', 'https://dead.example/',
        'https://slow.example/', 'https://err.example/', 'https://ok.example', 'http://127.0.0.1/admin']


def test_end_to_end():
    out, log, reqs = run_actor({'urls': URLS, 'maxRedirects': 5}, Path('/tmp/usc_e2e_1'))
    assert len(out) == 11  # 10 unique valid + 1 invalid row (duplicate ok.example removed)
    ok = out['https://ok.example']
    assert ok['statusCode'] == 200 and not ok['isBroken'] and ok['contentType'] == 'text/html'
    assert ok['contentLength'] == 1234 and ok['method'] == 'HEAD' and ok['redirectCount'] == 0
    old = out['http://old.example']
    assert old['statusCode'] == 301 and old['redirectCount'] == 3
    assert [h['statusCode'] for h in old['redirectChain']] == [301, 302, 308]
    assert old['finalUrl'] == 'https://ok.example/landing' and old['finalStatusCode'] == 200 and not old['isBroken']
    assert out['https://gone.example/x']['finalStatusCode'] == 404 and out['https://gone.example/x']['isBroken']
    nh = out['https://nohead.example/file.pdf']
    assert nh['finalStatusCode'] == 200 and nh['method'] == 'GET' and nh['contentType'] == 'application/pdf'
    lp = out['https://loop.example/a']
    assert lp['isRedirectLoop'] and lp['isBroken'] and lp['error'] == 'Redirect loop'
    ch = out['https://chain.example/0']
    assert ch['error'] == 'More than 5 redirects' and ch['isBroken']
    ev = out['https://evil.example/']
    assert 'non-public' in ev['error'] and ev['isBroken']
    assert not any('169.254' in u or '127.0.0.1' in u for _, u in reqs), 'must never request internal addresses'
    assert out['https://dead.example/']['error'] == 'DNS error: domain not found'
    assert out['https://slow.example/']['error'] == 'Server did not answer in time'
    assert out['https://err.example/']['finalStatusCode'] == 503 and out['https://err.example/']['isBroken']
    assert 'not charged' in out['http://127.0.0.1/admin']['error']
    assert 'Done: 10 URLs checked, 7 broken. 1 invalid inputs skipped.' in log


def test_no_follow_and_get_only():
    out, _, reqs = run_actor({'urls': ['http://old.example'], 'followRedirects': False, 'useHeadRequests': False},
                             Path('/tmp/usc_e2e_2'))
    r = out['http://old.example']
    assert r['statusCode'] == 301 and r['finalStatusCode'] == 301 and r['redirectCount'] == 0 and not r['isBroken']
    assert reqs == [['GET', 'http://old.example']]


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            f(); print('ok', n)
