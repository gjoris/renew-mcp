"""Polite HTTP access: one request at a time, >=1 s apart, cached in memory.

Everything downloaded here is untrusted data. It is only parsed as JSON,
never executed.
"""

from __future__ import annotations

import asyncio
import os
import time

import httpx

BASE_URL = "https://nl-be.renew.auto"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MIN_INTERVAL_S = max(1.0, float(os.environ.get("RENEW_MIN_INTERVAL_S", "1.2")))
CACHE_TTL_S = float(os.environ.get("RENEW_CACHE_TTL_S", "900"))
MAX_BYTES = 10 * 1024 * 1024  # a list page is ~1.1 MB
MAX_CACHE_ENTRIES = 500


class FetchError(RuntimeError):
    pass


class Fetcher:
    def __init__(self, base_url: str = BASE_URL, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = base_url
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, str]] = {}

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "nl-BE,nl;q=0.9"},
                timeout=httpx.Timeout(60.0, connect=15.0),
                follow_redirects=True,
                transport=self._transport,
            )
        return self._client

    def _cached(self, key: str) -> str | None:
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
            return hit[1]
        return None

    async def get_text(self, path: str, params: dict[str, str] | None = None) -> str:
        url = httpx.URL(path, params=params or {})
        key = str(url)
        if (hit := self._cached(key)) is not None:
            return hit
        async with self._lock:
            if (hit := self._cached(key)) is not None:
                return hit
            wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                resp = await self._get_client().get(url)
            except httpx.HTTPError as e:
                raise FetchError(f"network error for {key}: {e}") from None
            finally:
                self._last = time.monotonic()
            if resp.status_code == 404:
                raise FetchError(f"not found: {key}")
            if resp.status_code in (403, 429):
                raise FetchError(f"HTTP {resp.status_code} for {key}: the site is rate-limiting or blocking; wait before retrying")
            if resp.status_code != 200:
                raise FetchError(f"HTTP {resp.status_code} for {key}")
            if len(resp.content) > MAX_BYTES:
                raise FetchError(f"response too large for {key}")
            text = resp.text
            if len(self._cache) >= MAX_CACHE_ENTRIES:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = (time.monotonic(), text)
            return text
