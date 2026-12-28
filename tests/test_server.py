import asyncio
from pathlib import Path

import pytest

from renew_mcp import server
from renew_mcp.fetch import FetchError

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def fake_site(monkeypatch):
    calls = []

    async def get_text(path, params=None):
        calls.append((path, dict(params or {})))
        if path.endswith("details.html"):
            pid = params["productId"]
            if pid == "VEH_442712437":
                return (FIX / "detail_r5_aarschot.html").read_text("utf-8")
            if pid == "VEH_40400404":
                raise FetchError("not found: x")
            return 'window.APP_STATE={"page": {"data": {}}}'
        return (FIX / "list_r5.html").read_text("utf-8")

    monkeypatch.setattr(server.fetcher, "get_text", get_text)
    return calls


def run(coro):
    return asyncio.run(coro)


def test_search_radius_berlaar(fake_site):
    res = run(server.search_cars(brand="Renault", fuel="ev", model="R5", postcode="2590", radius_km=50, price_max=40000))
    ids = [c["id"] for c in res["cars"]]
    assert "VEH_442712437" in ids and "VEH_386566617" in ids
    assert all(c["distance_km"] <= 50 for c in res["cars"])
    assert res["cars"] == sorted(res["cars"], key=lambda c: c["distance_km"])
    params = fake_site[-1][1]
    assert params["energy.groupLabel.raw"] == "elektrisch"
    assert params["model.label.raw"] == "5"
    assert params["prices.customerDisplayPrice"] == "0-40000"


def test_search_filters_client_side(fake_site):
    res = run(server.search_cars(year_min=2026, km_max=10000, price_min=30000))
    assert res["count"] > 0
    assert all(c["year"] >= 2026 and c["km"] <= 10000 and c["price_eur"] >= 30000 for c in res["cars"])
    assert run(server.search_cars(year_max=2000))["count"] == 0
    assert run(server.search_cars(model="Scenic"))["count"] == 0


def test_search_validation(fake_site):
    with pytest.raises(ValueError):
        run(server.search_cars(radius_km=10))
    with pytest.raises(ValueError):
        run(server.search_cars(postcode="0000"))
    with pytest.raises(ValueError):
        run(server.search_cars(fuel="steam"))


def test_get_car(fake_site):
    d = run(server.get_car("https://nl-be.renew.auto/koop-voertuigen-occasions/details.html?productId=VEH_442712437"))
    assert d["price_eur"] == 34300
    for bad in ("VEH_40400404", "VEH_123456"):
        with pytest.raises(ValueError, match="not found"):
            run(server.get_car(bad))
    with pytest.raises(ValueError):
        run(server.get_car("nonsense"))


def test_main_runs_stdio_server_and_quiets_httpx(monkeypatch):
    import logging

    ran = []
    monkeypatch.setattr(server.server, "run", lambda: ran.append(True))
    server.main()
    assert ran == [True]
    assert logging.getLogger("httpx").level == logging.WARNING


@pytest.mark.parametrize(
    "query,term,match",
    [("Kangoo", "Kangoo Z.E.", True), ("Kangoo", "Kangoo", True), ("5", "500", False),
     ("Megane E-Tech", "Megane", True), ("Scenic", "Megane E-Tech", False)],
)
def test_model_term_matching(query, term, match):
    assert server.term_matches(server.model_tokens(query), term) is match
