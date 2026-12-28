"""Live structure check over stdio, independent of which cars are in stock.

Checks: tools/list, a filtered search (fuel, brand, price, km, radius) whose
results respect the filters, server-side model filtering, page 2, and get_car.
Exit code 1 with a reason on the first failure.
"""

import asyncio
import json
import sys

from mcp import Client
from mcp.client.stdio import StdioServerParameters


def check(cond: bool, msg: str) -> None:
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        sys.exit(1)


async def call(client: Client, tool: str, args: dict) -> dict:
    res = await client.call_tool(tool, args)
    check(not res.is_error, f"{tool}({args}) returned no error")
    return json.loads(res.content[0].text)


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "renew-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        check({"search_cars", "get_car"} <= names, f"tools/list has search_cars and get_car ({sorted(names)})")

        ev = await call(client, "search_cars", {"fuel": "elektrisch", "limit": 500})
        check(ev["site_total"] >= 20, f"electric stock is plausible ({ev['site_total']} cars)")
        check(ev["pages_fetched"] >= 2 and ev["count"] > 24, "pagination returns more than one page")
        check(all(c["fuel"] and "lektr" in c["fuel"].lower() for c in ev["cars"]), "fuel filter applied")
        check(all(c["price_eur"] for c in ev["cars"]), "every car has a price")

        f = await call(client, "search_cars", {"brand": "Renault", "fuel": "elektrisch", "price_max": 40000,
                                               "km_max": 50000, "postcode": "2590", "radius_km": 100, "limit": 500})
        check(f["count"] > 0, f"Renault EVs within 100 km of 2590 ({f['count']})")
        check(f["site_total"] < ev["site_total"], "brand/price/km filters reduce the site total")
        check(all(c["brand"].lower() == "renault" for c in f["cars"]), "brand filter applied")
        check(all(c["distance_km"] is not None and c["distance_km"] <= 100 for c in f["cars"]), "dealer coordinates present")

        model = f["cars"][0]["model"]
        m = await call(client, "search_cars", {"brand": "Renault", "model": model, "fuel": "elektrisch"})
        check(m["count"] > 0 and all(c["model"] == model for c in m["cars"]), f"model filter for {model!r}")
        check(m["site_total"] < ev["site_total"], "model filter is applied by the site")

        d = await call(client, "get_car", {"car": f["cars"][0]["id"]})
        check(d["id"] == f["cars"][0]["id"] and d["price_eur"], "get_car returns the same car with a price")
        check(isinstance(d["equipment"], list) and "heat_pump" in d and d["warranty"] is not None, "detail has equipment and warranty")


asyncio.run(main())
