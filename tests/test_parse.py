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
    assert any(c["available_from_hint"] == "25/04/27" for c in cars)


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
