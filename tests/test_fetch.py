import asyncio

import httpx
import pytest

from renew_mcp import fetch
from renew_mcp.fetch import Fetcher, FetchError


def make(handler):
    return Fetcher(transport=httpx.MockTransport(handler))


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    real_sleep = asyncio.sleep

    async def fake_sleep(s):
        waited.append(s)
        await real_sleep(0)  # still yield, so concurrent callers interleave

    monkeypatch.setattr(fetch.asyncio, "sleep", fake_sleep)
    return waited


def test_caches_and_throttles(sleeps):
    hits = []

    def handler(req):
        hits.append(str(req.url))
        return httpx.Response(200, text=f"page {req.url.params.get('page')}")

    f = make(handler)

    async def go():
        a = await f.get_text("/x", {"page": "1"})
        b = await f.get_text("/x", {"page": "1"})
        c = await f.get_text("/x", {"page": "2"})
        return a, b, c

    assert asyncio.run(go()) == ("page 1", "page 1", "page 2")
    assert len(hits) == 2
    assert hits[0].startswith("https://nl-be.renew.auto/x?")
    assert len(sleeps) == 1 and 0 < sleeps[0] <= fetch.MIN_INTERVAL_S


def test_sends_browser_headers(sleeps):
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, text="ok")

    asyncio.run(make(handler).get_text("/"))
    assert "Mozilla" in seen["user-agent"] and seen["accept-language"].startswith("nl-BE")


def test_cache_hit_inside_lock(sleeps):
    """Two concurrent callers for the same URL cause one request."""
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text="x")

    f = make(handler)

    async def go():
        await f.get_text("/warm")  # makes the next request wait for the throttle
        return await asyncio.gather(f.get_text("/same"), f.get_text("/same"))

    assert asyncio.run(go()) == ["x", "x"]
    assert len(hits) == 2


def test_cache_expires(monkeypatch, sleeps):
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text="x")

    f = make(handler)
    asyncio.run(f.get_text("/a"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(f.get_text("/a"))
    assert len(hits) == 2


def test_cache_evicts_oldest(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_CACHE_ENTRIES", 2)
    f = make(lambda req: httpx.Response(200, text=req.url.path))

    async def go():
        for p in ("/1", "/2", "/3"):
            await f.get_text(p)

    asyncio.run(go())
    assert len(f._cache) == 2 and not any(k.endswith("/1") for k in f._cache)


@pytest.mark.parametrize(
    "status,match",
    [(404, "not found"), (403, "rate-limiting"), (429, "rate-limiting"), (500, "HTTP 500")],
)
def test_http_errors(status, match, sleeps):
    with pytest.raises(FetchError, match=match):
        asyncio.run(make(lambda req: httpx.Response(status)).get_text("/e"))


def test_too_large(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(lambda req: httpx.Response(200, text="abcdef")).get_text("/big"))


def test_network_error(sleeps):
    def handler(req):
        raise httpx.ConnectError("boom")

    with pytest.raises(FetchError, match="network error"):
        asyncio.run(make(handler).get_text("/n"))
