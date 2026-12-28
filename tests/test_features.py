"""Step definitions for the behaviour scenarios in tests/features."""

import asyncio

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from renew_mcp import server
from tests.fakesite import FakeSite, clone, saved_r5_records

scenarios("features")


@pytest.fixture
def ctx():
    return {}


@given("the Renew site has the saved R5 stock", target_fixture="site")
def site(monkeypatch):
    s = FakeSite(saved_r5_records())
    monkeypatch.setattr(server, "fetcher", s)
    return s


@given(parsers.parse("the stock is copied to {n:d} cars"))
def copied(site, n):
    base = site.records
    site.records = [clone(base[i % len(base)], i) for i in range(n)]


@given(parsers.parse('the stock also has a "{a}" and a "{b}"'))
def kangoos(site, a, b):
    base = site.records[0]
    site.records += [
        clone(base, 1, model__label=a, name=f"renault {a.lower()}"),
        clone(base, 2, model__label=b, name=f"renault {b.lower()}"),
    ]


@given(parsers.parse('the stock is copied to {n:d} cars as "{a}" and "{b}"'))
def copied_as(site, n, a, b):
    base = site.records[0]
    site.records = [
        clone(base, i, model__label=(a if i % 2 else b), name=f"renault {(a if i % 2 else b).lower()}") for i in range(n)
    ]


@given(parsers.parse("car {i:d} repeats car {j:d}"))
def repeats(site, i, j):
    site.records[i - 1] = site.records[j - 1]


@given(parsers.parse("the page limit is {n:d}"))
def page_limit(monkeypatch, n):
    monkeypatch.setattr(server, "MAX_PAGES", n)


@given("the site ignores price and mileage filters")
def ignores(site):
    site._match = lambda rec, params: True


@given(parsers.parse('the dealer of "{pid}" has no coordinates'))
def no_coords(site, pid):
    for r in site.records:
        if r["productId"] == pid:
            r["vehicleExhibitionSite"]["geolocalization"] = {}


@given(parsers.parse('the dealer of "{pid}" has no coordinates and postcode "{pc}"'))
def no_coords_pc(site, pid, pc):
    for r in site.records:
        if r["productId"] == pid:
            r["vehicleExhibitionSite"]["geolocalization"] = {}
            r["vehicleExhibitionSite"]["address"]["postalCode"] = pc


@given(parsers.parse('the site answers "{message}"'))
def site_fails(site, message):
    site.fail_with = message


def _search(ctx, kwargs, expect_error=False):
    try:
        ctx["result"] = asyncio.run(server.search_cars(limit=500, **kwargs))
    except ValueError as e:
        if not expect_error:
            raise
        ctx["error"] = str(e)


ARGS = {
    'brand "Renault", fuel "elektrisch", postcode "2590" and radius 50 km': dict(
        brand="Renault", fuel="elektrisch", postcode="2590", radius_km=50
    ),
    'model "R5"': dict(model="R5"),
    'model "Kangoo"': dict(model="Kangoo"),
    'model "Megane E-Tech"': dict(model="Megane E-Tech"),
    'model "Twingo"': dict(model="Twingo"),
    'fuel "elektrisch"': dict(fuel="elektrisch"),
    "price 30000 to 34000 euro, at most 10000 km and year 2025 to 2026": dict(
        price_min=30000, price_max=34000, km_max=10000, year_min=2025, year_max=2026
    ),
    'postcode "2590" and radius 50 km': dict(postcode="2590", radius_km=50),
    "radius 10 km only": dict(radius_km=10),
    'postcode "0000"': dict(postcode="0000"),
    'fuel "steam"': dict(fuel="steam"),
}


@when(parsers.parse("I search with {args} expecting an error"))
def search_error(ctx, args):
    _search(ctx, ARGS[args], expect_error=True)
    assert "error" in ctx


@when(parsers.re(r"I search with (?P<args>(?!.*expecting an error).+)"))
def search(ctx, args):
    _search(ctx, ARGS[args])


def _cars(ctx):
    return ctx["result"]["cars"]


@then(parsers.parse('the results contain "{pid}" at "{dealer}" for {price:d} euro'))
def contains(ctx, pid, dealer, price):
    car = next(c for c in _cars(ctx) if c["id"] == pid)
    assert car["dealer"]["name"] == dealer and car["price_eur"] == price


@then(parsers.parse("every car is within {km:d} km, nearest first"))
def within(ctx, km):
    d = [c["distance_km"] for c in _cars(ctx)]
    assert d and all(x <= km for x in d) and d == sorted(d)
    assert ctx["result"]["origin"]["postcode"] == "2590"


@then(parsers.parse('the site was asked for fuel "{fuel}" and brand "{brand}"'))
def asked_fuel_brand(site, fuel, brand):
    params = site.requests[-1][1]
    assert params["energy.groupLabel.raw"] == fuel and params["brand.label.raw"] == brand


@then(parsers.parse('the site was asked for model "{model}"'))
def asked_model(site, model):
    assert site.requests[-1][1]["model.label.raw"] == model


@then(parsers.parse('the site was asked for models "{a}" and "{b}"'))
def asked_models(site, a, b):
    asked = {p.get("model.label.raw") for _, p in site.requests} - {None}
    assert asked == {a, b}


@then("the site was never asked for all pages without a model")
def no_full_read(site):
    assert all("model.label.raw" in p for _, p in site.requests if p.get("page"))


@then(parsers.parse("{n:d} pages were read"))
def pages_read(ctx, n):
    assert ctx["result"]["pages_fetched"] == n


@then("the site was not asked for a model")
def not_asked_model(site):
    assert all("model.label.raw" not in p for _, p in site.requests)


@then(parsers.parse("{n:d} cars are found"))
def found(ctx, n):
    assert ctx["result"]["count"] == n


@then(parsers.parse("{n:d} cars are found from {pages:d} pages"))
def found_pages(ctx, n, pages):
    assert ctx["result"]["count"] == n and ctx["result"]["pages_fetched"] == pages


@then("the cars are sorted by price, cheapest first")
def by_price(ctx):
    p = [c["price_eur"] for c in _cars(ctx)]
    assert p == sorted(p)


@then("no car has a distance")
def no_distance(ctx):
    assert all("distance_km" not in c for c in _cars(ctx))


@then("the result says it was truncated")
def truncated(ctx):
    assert "truncated" in ctx["result"]


@then("every car costs 30000 to 34000 euro, has at most 10000 km and is from 2025 or 2026")
def filtered(ctx):
    cars = _cars(ctx)
    assert cars
    assert all(30000 <= c["price_eur"] <= 34000 and c["km"] <= 10000 and 2025 <= c["year"] <= 2026 for c in cars)


@then(parsers.parse('"{pid}" is about {km:d} km away'))
def about(ctx, pid, km):
    car = next(c for c in _cars(ctx) if c["id"] == pid)
    assert abs(car["distance_km"] - km) < 3


@then(parsers.parse('"{pid}" is not in the results'))
def not_in(ctx, pid):
    assert all(c["id"] != pid for c in _cars(ctx))


@then(parsers.parse('the error mentions "{text}"'))
def error_mentions(ctx, text):
    assert text in ctx["error"]


@then("the site was not contacted")
def not_contacted(site):
    assert site.requests == []


@when(parsers.parse('I ask for car "{ref}" expecting an error'))
def ask_error(ctx, ref):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.get_car(ref))
    ctx["error"] = str(e.value)


@when(parsers.re(r'I ask for car "(?P<ref>[^"]+)"$'))
def ask(ctx, ref):
    ctx["car"] = asyncio.run(server.get_car(ref))


@then(parsers.parse('I get car "{pid}" for {price:d} euro with warranty "{label}"'))
def got_car(ctx, pid, price, label):
    c = ctx["car"]
    assert c["id"] == pid and c["price_eur"] == price and c["warranty"]["label"] == label


@then("the heat pump flag is unknown")
def hp_unknown(ctx):
    assert ctx["car"]["heat_pump"] is None and ctx["car"]["heat_pump_evidence"] == []


@then("the car likely has a heat pump according to a Renault source")
def hp_likely(ctx):
    hint = ctx["car"]["likely_equipment"]["heat_pump"]
    assert hint["value"] is True and "renault" in hint["source"]
