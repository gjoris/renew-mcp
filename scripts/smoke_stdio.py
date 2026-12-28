"""Live smoke test over stdio: tools/list, then electric Renaults within 50 km of Berlaar (2590)."""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "renew-mcp"])
    async with Client(params, read_timeout_seconds=180) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool(
            "search_cars",
            {"brand": "Renault", "fuel": "elektrisch", "postcode": "2590", "radius_km": 50, "limit": 500},
        )
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} electric Renaults within 50 km of 2590 "
              f"(site total {data['site_total']}, {data['pages_fetched']} pages, {time.time() - t0:.1f}s)")
        for c in data["cars"]:
            d = c["dealer"]
            print(f"  {c['distance_km']:5.1f} km  EUR {c['price_eur']:>6}  {c['year']}  {c['km']:>6} km  "
                  f"{c['model']:>14} {str(c['battery_kwh']):>5} kWh  {(c['version'] or '')[:32]:32}  {d['name']} ({d['city']})")
        hit = [c for c in data["cars"] if c["model"] == "5" and c["battery_kwh"] == 52 and "AARSCHOT" in (c["dealer"]["city"] or "")]
        print("R5 52 kWh in Aarschot:", [(c["id"], c["price_eur"]) for c in hit])
        r5 = await client.call_tool("search_cars", {"model": "R5", "postcode": "2590", "radius_km": 50})
        print("model='R5' (no fuel/brand):", json.loads(r5.content[0].text)["count"])
        if hit:
            det = await client.call_tool("get_car", {"car": hit[0]["id"]})
            d = json.loads(det.content[0].text)
            print("get_car:", {k: d[k] for k in ("version", "price_eur", "heat_pump", "tow_hitch", "camera_360",
                                                  "reserved", "web_reservable", "accident_free")})
            print("  warranty:", d["warranty"], "\n  battery:", d["battery"])
        if not hit:
            sys.exit(1)


asyncio.run(main())
