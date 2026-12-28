"""A fake Renew site for behaviour tests.

It serves list pages (24 cars each, 1-based `page`) and detail pages in the
same `window.APP_STATE=JSON.parse("...")` format as the real site, and applies
the site's own filters to a list of vehicle records.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from renew_mcp import parse
from renew_mcp.fetch import FetchError

FIX = Path(__file__).parent / "fixtures"
PAGE_SIZE = 24


def wrap(state: dict[str, Any]) -> str:
    return "<script>window.APP_STATE=JSON.parse(" + json.dumps(json.dumps(state)) + ");</script>"


def saved_r5_records() -> list[dict[str, Any]]:
    return parse.parse_list((FIX / "list_r5.html").read_text("utf-8"))["cars"]


def clone(rec: dict[str, Any], n: int, **changes: Any) -> dict[str, Any]:
    r = copy.deepcopy(rec)
    r["productId"] = f"VEH_{900000000 + n}"
    for path, value in changes.items():
        keys = path.split("__")
        d = r
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = value
    return r


class FakeSite:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = records
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.fail_with: str | None = None

    def _match(self, rec: dict[str, Any], params: dict[str, str]) -> bool:
        def eq(path: tuple[str, ...], key: str) -> bool:
            want = params.get(key)
            return want is None or str(parse._g(rec, *path) or "").lower() == want.lower()

        def rng(value: Any, key: str) -> bool:
            if key not in params:
                return True
            lo, hi = (int(x) for x in params[key].split("-"))
            return value is not None and lo <= value <= hi

        return (
            eq(("energy", "groupLabel"), "energy.groupLabel.raw")
            and eq(("brand", "label"), "brand.label.raw")
            and eq(("model", "label"), "model.label.raw")
            and rng(parse.price(rec), "prices.customerDisplayPrice")
            and rng(rec.get("mileage"), "mileage")
        )

    async def get_text(self, path: str, params: dict[str, str] | None = None) -> str:
        params = dict(params or {})
        self.requests.append((path, params))
        if self.fail_with:
            raise FetchError(self.fail_with)
        if path == parse.DETAIL_PATH:
            for r in self.records:
                if r["productId"] == params.get("productId"):
                    return wrap({"page": {"data": {"productParams": {"data": r}}}})
            return wrap({"page": {"data": {}}})
        hits = [r for r in self.records if self._match(r, params)]
        page = int(params.get("page", "1"))
        chunk = hits[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        models = sorted({str(parse._g(r, "model", "label")) for r in hits})
        data = {
            "currentPage": page - 1,
            "pageSize": PAGE_SIZE,
            "totalElements": len(hits),
            "totalPages": (len(hits) + PAGE_SIZE - 1) // PAGE_SIZE,
            "data": chunk,
            "facets": [
                {"name": "model.label.raw_terms", "type": "term", "terms": [{"term": m, "count": 1} for m in models]},
                {"name": "co2_min", "type": "min", "min": {"value": 0}},
            ],
        }
        return wrap({"page": {"data": {"content": {"contentZone": {"slice1": "x", "slice2": {"data": data}}}}}})
