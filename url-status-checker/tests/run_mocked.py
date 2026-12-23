"""Helper for tests: runs the Actor against a fake web (httpx.MockTransport)."""
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import httpx  # noqa: E402
import fakeweb  # noqa: E402
import src.main as m  # noqa: E402

_Real = httpx.AsyncClient


class MockClient(_Real):
    def __init__(self, *a, **kw):
        kw['transport'] = httpx.MockTransport(fakeweb.handler)
        super().__init__(*a, **kw)


m.httpx.AsyncClient = MockClient
try:
    asyncio.run(m.main())
finally:
    Path(os.environ['CRAWLEE_STORAGE_DIR'], 'requests.json').write_text(json.dumps(fakeweb.LOG))
