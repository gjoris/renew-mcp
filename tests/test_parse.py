from pathlib import Path

import pytest

from renew_mcp import parse
from renew_mcp.server import model_matches, model_tokens

FIX = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIX / name).read_text("utf-8")


def test_extract_state_rejects_missing_marker():
    with pytest.raises(parse.ParseError):
        parse.extract_state("<html>no state</html>")


def test_extract_state_plain_object():
    assert parse.extract_state('x window.APP_STATE={"a": [1, 2]};') == {"a": [1, 2]}


def test_extract_state_unterminated():
    with pytest.raises(parse.ParseError):
        parse.extract_state('window.APP_STATE=JSON.parse("{\\"a')


def test_parse_list_r5():
    data = parse.parse_list(read("list_r5.html"))
    assert data["total"] == 12
    assert len(data["cars"]) == 12
    assert "5" in data["facets"]["model.label.raw_terms"]
    cars = [parse.summarize(r) for r in data["cars"]]
    aarschot = [c for c in cars if c["id"] == "VEH_442712437"][0]
    assert aarschot["price_eur"] == 34300
    assert aarschot["dealer"]["city"] == "AARSCHOT"
    assert aarschot["battery_kwh"] == 52
    assert aarschot["warranty"] == "Renew start 12 maanden"
    assert aarschot["url"].endswith("details.html?productId=VEH_442712437")
    assert any(c["available_from"] == "2027-04-25" and c["available_from_text"] == "DISPO 25/04/27" for c in cars)


def test_parse_list_without_vehicles():
    with pytest.raises(parse.ParseError):
        parse.parse_list('window.APP_STATE={"page": {"data": {}}}')


def test_detail_r5_aarschot():
    rec = parse.parse_detail_record(read("detail_r5_aarschot.html"))
    d = parse.detail(rec)
    assert d["id"] == "VEH_442712437"
    assert d["dealer"]["name"] == "GROUP PASHUYSEN AARSCHOT"
    assert d["dealer"]["lat"] == pytest.approx(50.9788, abs=1e-3)
    assert d["warranty"]["months"] == 12
    assert d["battery"]["soh_pct"] == 99
    assert d["accident_free"] is True
    assert d["web_reservable"] is False
    assert d["heat_pump"] is None and d["equipment_note"]


def test_detail_r4_equipment():
    d = parse.detail(parse.parse_detail_record(read("detail_r4_liege.html")))
    assert "Achteruitrijcamera" in d["equipment"]
    assert d["camera_360"] is None  # only a rear camera
    assert d["battery"]["ownership"].startswith("bought")
    assert d["images"]


def test_detail_missing_returns_none():
    assert parse.parse_detail_record('window.APP_STATE={"page": {"data": {}}}') is None


@pytest.mark.parametrize(
    "line,flag",
    [
        ("Warmtepomp", "heat_pump"),
        ("Pompe à chaleur", "heat_pump"),
        ("Trekhaak afneembaar", "tow_hitch"),
        ("Caméra 360°", "camera_360"),
        ("360° camera", "camera_360"),
        ("Around View Monitor", "camera_360"),
    ],
)
def test_flags_positive(line, flag):
    assert parse.equipment_flags([line])[flag] is True


def test_flags_no_false_positive():
    f = parse.equipment_flags(["Achteruitrijcamera", "Alu velgen 18\"", "Batterij 360 V"])
    assert f["camera_360"] is None and f["heat_pump"] is None and f["tow_hitch"] is None


@pytest.mark.parametrize(
    "q,toks", [("R5", ["5"]), ("Renault 5 E-Tech", ["5"]), ("r 5", ["5"]), ("Megane E-Tech", ["megane"])]
)
def test_model_tokens(q, toks):
    assert model_tokens(q) == toks


def test_model_matches_uses_model_not_version():
    rec = {"model": {"label": "4"}, "name": "renault 4", "version": {"label": "52 kWh 150 cv"}}
    assert model_matches(["4"], rec)
    assert not model_matches(["5"], rec)


def test_battery_drops_implausible_range():
    assert parse.battery({"battery": {"type": 52, "autonomy": 51.5}})["range_km"] is None
    assert parse.battery({"battery": {"type": 52, "autonomy": 399}})["range_km"] == 399


def _rec(model, version, description="", kwh=None, brand="Renault"):
    rec = {"brand": {"label": brand}, "model": {"label": model}, "version": {"label": version},
           "description": description, "productId": "VEH_1"}
    if kwh is not None:
        rec["battery"] = {"type": kwh}
    return rec


@pytest.mark.parametrize(
    "rec,kwh,source",
    [
        (_rec("5", "R Techno 150 hp comfort range", kwh=52), 52, "site"),
        (_rec("Spring", "Journey | 27.5 kWh 80cv | Caméra", kwh=0, brand="Dacia"), 27.5, "title"),
        (_rec("Kona", "Electric Techno 39,2kWh", brand="Hyundai"), 39.2, "title"),
        (_rec("e-Golf", "Intens 100KW Batterij 35.8KWH Automaat", brand="Volkswagen"), 35.8, "title"),
        (_rec("Megane E-Tech", "techno EV60 220hp optimum charge"), 60, "title"),
        (_rec("A390", "GT", "Batterij: 89 kWh / Verbruik: 17,1 kWh/100 km", brand="Alpine"), 89, "description"),
        (_rec("Scenic", "E-Tech Electric 220 Long Range Techno"), 87, "trim"),
        (_rec("Scenic", "techno comfort range 170 hp"), 60, "trim"),
        (_rec("4", "E-Tech electric 150 hp comfort range Iconic"), 52, "trim"),
        (_rec("5", "R5 Evolution urban range 120 hp"), 40, "trim"),
        (_rec("Megane", "Iconic 220hp optimum charge"), 60, "trim"),
        (_rec("Kangoo", "E-TECH electric L1 advance"), 45, "trim"),
    ],
)
def test_battery_capacity_fallbacks(rec, kwh, source):
    b = parse.battery(rec)
    assert b["capacity_kwh"] == kwh
    assert b["capacity_source"] == source
    s = parse.summarize(rec)
    assert s["battery_kwh"] == kwh and s["battery_kwh_source"] == source


@pytest.mark.parametrize(
    "rec",
    [
        _rec("Zoe", "B-RENT*109CV*DE DIRECTION*"),
        _rec("Master", "E-Tech", "Verbruik 22 kWh/100km"),
        _rec("Kangoo", "E-TECH electric GSR2 L2 advance comfort range AC22/DC80"),
        _rec("Corsa-e", "ELEG CORSA-E 4D ELEKTRISCH 100KW 136 PK", brand="Opel"),
        _rec("Clio", "TCe 90 techno", brand="Renault"),
    ],
)
def test_battery_capacity_unknown(rec):
    b = parse.battery(rec)
    assert b is None or b["capacity_kwh"] is None
    assert parse.summarize(rec)["battery_kwh"] is None


@pytest.mark.parametrize(
    "page,msg",
    [
        ('window.APP_STATE=JSON.parse("{not json");', "not valid JSON"),
        ("window.APP_STATE={not json};", "not valid JSON"),
        ("window.APP_STATE=loadState();", "unexpected"),
        ('window.APP_STATE=JSON.parse("[1]");', "not an object"),
    ],
)
def test_extract_state_errors(page, msg):
    with pytest.raises(parse.ParseError, match=msg):
        parse.extract_state(page)


def test_parse_list_skips_odd_entries():
    page = (
        'window.APP_STATE={"page": {"data": {"content": {"contentZone": {"a": 1, "b": {"data": '
        '{"totalElements": 1, "data": [{"productId": "VEH_1"}, {"x": 1}], '
        '"facets": [{"type": "term", "name": "m", "terms": [{"term": "5"}, "junk"]}, "junk"]}}}}}}}'
    )
    data = parse.parse_list(page)
    assert [r["productId"] for r in data["cars"]] == ["VEH_1"]
    assert data["facets"] == {"m": ["5"]}


def test_content_zone_not_a_dict():
    with pytest.raises(parse.ParseError):
        parse.parse_list('window.APP_STATE={"page": {"data": {"content": {"contentZone": []}}}}')


def test_small_helpers():
    assert parse._num("12,5") == 12.5 and parse._num("abc") is None and parse._num(True) is None
    assert parse._num("40") == 40
    assert parse._strip_html("") is None and parse._strip_html("<p> a &amp; b </p>") == "a & b"
    assert parse.year({"modelYear": 2024, "firstRegistrationDate": "2023-01-01"}) == 2024
    assert parse.year({"firstRegistrationDate": "?"}) is None
    assert parse._g([1], 5) is None
    assert parse._kwh_in("1 kWh, 500 kWh and 52 kWh") == 52
    assert parse._labels([{"label": "A"}, {"x": 1}, " B ", 3]) == ["A", "B"]
    assert parse.warranty({}) is None


@pytest.mark.parametrize(
    "model,version,expected",
    [
        ("5", "R Techno 150 hp comfort range", {"heat_pump"}),
        ("5", "R Iconic cinq 150 hp comfort range", {"heat_pump"}),
        ("5", "R5 dispo 24/12/2026 - Roland Garros", {"heat_pump"}),
        ("5", "R5 Evolution | 40kWh 120cv Urban Range", set()),  # early evolution: unverified
        ("4", "E-Tech electric 150 hp comfort range Techno", {"heat_pump"}),
        ("4", "E-Tech electric 150 hp comfort range Iconic", {"heat_pump", "camera_360"}),
        ("4", "R4 Evolution 120 urban range", {"heat_pump"}),
        ("Zoe", "Intens R110", set()),
    ],
)
def test_likely_equipment_from_trim(model, version, expected):
    rec = _rec(model, version)
    hints = parse.likely_equipment(rec)
    assert set(hints) == expected
    for h in hints.values():
        assert h["source"].startswith("https://") and h["basis"]


def test_likely_equipment_not_for_other_brands():
    assert parse.likely_equipment(_rec("5", "Techno", brand="Dacia")) == {}


def test_detail_adds_hints_only_where_flag_is_unknown():
    d = parse.detail(parse.parse_detail_record(read("detail_r5_aarschot.html")))
    assert d["heat_pump"] is None  # evidence-based flag untouched
    assert d["likely_equipment"]["heat_pump"]["value"] is True
    rec = _rec("5", "R Techno 150 hp comfort range")
    rec["equipments"] = [{"label": "Warmtepomp"}]
    d = parse.detail(rec)
    assert d["heat_pump"] is True and "heat_pump" not in d["likely_equipment"]


@pytest.mark.parametrize(
    "version,description,iso,text",
    [
        ("R5 Techno - DISPO 25/04/27", "", "2027-04-25", "DISPO 25/04/27"),
        ("R5 dispo 10/02/27 - Techno", "", "2027-02-10", "dispo 10/02/27"),
        ("R5 dispo 24/12/2026 - Roland Garros", "", "2026-12-24", "dispo 24/12/2026"),
        ("Scenic disponible le 3.5.2027", "", "2027-05-03", "disponible le 3.5.2027"),
        ("Scenic disponible à partir du 01/06/2027", "", "2027-06-01", "disponible à partir du 01/06/2027"),
        ("R4 Techno", "Beschikbaar vanaf 15/03/2027", "2027-03-15", "Beschikbaar vanaf 15/03/2027"),
        ("R4 Techno", "Wagen leverbaar vanaf 2-4-2027.", "2027-04-02", "leverbaar vanaf 2-4-2027"),
        ("R4 Techno", "Levering: 20/01/2027", "2027-01-20", "Levering: 20/01/2027"),
        ("R4 Techno", "Beschikbaar op 7/8/27", "2027-08-07", "Beschikbaar op 7/8/27"),
    ],
)
def test_availability_dates(version, description, iso, text):
    s = parse.summarize(_rec("5", version, description))
    assert s["available_from"] == iso
    assert s["available_from_text"] == text


@pytest.mark.parametrize(
    "version,description",
    [
        ("R5 Techno", "Eerste inschrijving: 24/09/2023"),  # a date, but not availability
        ("R5 dispo 31/02/27", ""),  # impossible date
        ("R5 Techno", "Beschikbaar in diverse kleuren"),
    ],
)
def test_no_availability_date(version, description):
    s = parse.summarize(_rec("5", version, description))
    assert s["available_from"] is None and s["available_from_text"] is None
