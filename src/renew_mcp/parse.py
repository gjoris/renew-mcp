"""Parse Renew pages. The stock lives in `window.APP_STATE=JSON.parse("...")`.

The page content is untrusted: we locate the JS string literal, decode it as a
JSON string and then as JSON. Nothing is ever evaluated.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from datetime import date
from typing import Any

BASE_URL = "https://nl-be.renew.auto"
DETAIL_PATH = "/koop-voertuigen-occasions/details.html"
LIST_PATH = "/koop-voertuigen-occasions"

_MARKER = "window.APP_STATE="


class ParseError(ValueError):
    pass


def extract_state(page: str) -> dict[str, Any]:
    i = page.find(_MARKER)
    if i < 0:
        raise ParseError("APP_STATE not found: the page layout changed")
    rest = page[i + len(_MARKER):]
    if rest.startswith('JSON.parse("'):
        start = len('JSON.parse("')
        j = start
        n = len(rest)
        while j < n:
            ch = rest[j]
            if ch == "\\":
                j += 2
                continue
            if ch == '"':
                break
            j += 1
        else:
            raise ParseError("unterminated APP_STATE string")
        try:
            # JS escapes in this literal are a subset of JSON's (\" \\ \uXXXX \n ...).
            inner = json.loads('"' + rest[start:j] + '"')
            state = json.loads(inner)
        except json.JSONDecodeError as e:
            raise ParseError(f"APP_STATE is not valid JSON: {e}") from None
    elif rest.startswith("{"):
        try:
            state, _ = json.JSONDecoder().raw_decode(rest)
        except json.JSONDecodeError as e:
            raise ParseError(f"APP_STATE is not valid JSON: {e}") from None
    else:
        raise ParseError("unexpected APP_STATE format")
    if not isinstance(state, dict):
        raise ParseError("APP_STATE is not an object")
    return state


def _content_zone(state: dict[str, Any]) -> dict[str, Any]:
    try:
        zone = state["page"]["data"]["content"]["contentZone"]
    except (KeyError, TypeError):
        return {}
    return zone if isinstance(zone, dict) else {}


def parse_list(page: str) -> dict[str, Any]:
    """Return {"total", "page", "page_size", "total_pages", "cars": [raw records], "facets": {...}}."""
    state = extract_state(page)
    for slice_ in _content_zone(state).values():
        if not isinstance(slice_, dict):
            continue
        data = slice_.get("data")
        if isinstance(data, dict) and isinstance(data.get("data"), list) and "totalElements" in data:
            facets: dict[str, list[str]] = {}
            for f in data.get("facets") or []:
                if isinstance(f, dict) and f.get("type") == "term":
                    facets[str(f.get("name"))] = [str(t.get("term")) for t in f.get("terms") or [] if isinstance(t, dict)]
            return {
                "total": int(data.get("totalElements") or 0),
                "page": int(data.get("currentPage") or 0),
                "page_size": int(data.get("pageSize") or 0),
                "total_pages": int(data.get("totalPages") or 0),
                "cars": [r for r in data["data"] if isinstance(r, dict) and r.get("productId")],
                "facets": facets,
            }
    raise ParseError("vehicle list not found in APP_STATE: the page layout changed")


def parse_detail_record(page: str) -> dict[str, Any] | None:
    """The single vehicle on a details page, or None when the car is gone."""
    state = extract_state(page)
    try:
        rec = state["page"]["data"]["productParams"]["data"]
    except (KeyError, TypeError):
        return None
    return rec if isinstance(rec, dict) and rec.get("productId") else None


# ---------------------------------------------------------------- helpers


def norm(s: Any) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _g(d: Any, *path: Any) -> Any:
    for p in path:
        if isinstance(d, dict):
            d = d.get(p)
        elif isinstance(d, list) and isinstance(p, int) and -len(d) <= p < len(d):
            d = d[p]
        else:
            return None
    return d


def _num(v: Any) -> float | int | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        f = float(str(v).replace(",", "."))
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _strip_html(s: Any) -> str | None:
    if not s:
        return None
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s)))).strip() or None


def car_url(product_id: str) -> str:
    return f"{BASE_URL}{DETAIL_PATH}?productId={product_id}"


def _site(rec: dict[str, Any]) -> dict[str, Any]:
    site = rec.get("vehicleExhibitionSite") or rec.get("dealer") or _g(rec, "dealers", 0) or {}
    return site if isinstance(site, dict) else {}


def dealer(rec: dict[str, Any]) -> dict[str, Any]:
    s = _site(rec)
    addr = s.get("address") or {}
    geo = s.get("geolocalization") or {}
    return {
        "name": s.get("name") or _g(rec, "seller", "name"),
        "seller": _g(rec, "seller", "name"),
        "street": addr.get("streetAddress"),
        "postcode": addr.get("postalCode"),
        "city": addr.get("locality"),
        "phone": _g(s, "telephone", "value"),
        "dealer_id": s.get("dealerId"),
        "lat": _num(geo.get("lat")),
        "lon": _num(geo.get("lon")),
    }


def price(rec: dict[str, Any]) -> int | None:
    p = _g(rec, "prices", 0) or {}
    v = _num(p.get("customerDisplayPrice")) or _num(p.get("priceWithTaxes"))
    return int(v) if v is not None else None


def year(rec: dict[str, Any]) -> int | None:
    my = _num(rec.get("modelYear"))
    if my:
        return int(my)
    d = str(rec.get("firstRegistrationDate") or "")
    return int(d[:4]) if re.match(r"\d{4}", d) else None


def warranty(rec: dict[str, Any]) -> dict[str, Any] | None:
    w = rec.get("warrantyInfo")
    if not isinstance(w, dict) or not w:
        return None
    label = w.get("groupLabel") or w.get("label")
    months = _num(w.get("duration"))
    title = " ".join(x.capitalize() if i == 0 else x for i, x in enumerate(str(label or "").split()))
    return {
        "label": f"{title} {months} maanden".strip() if months else title or None,
        "programme": label,
        "months": months,
        "description": _strip_html(w.get("description")),
    }


_KWH = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2})?)\s*kwh(?!\s*/\s*\d)", re.I)
_MEGANE_EV = re.compile(r"\bEV\s?(40|60)\b", re.I)

# Battery by model + trim name, as Renault markets them (checked 2026-12-28):
# R4/R5 https://nl.renault.be/elektrische-wagens/r5-e-tech-electric/aandrijfsysteem.html
#       https://nl.renault.be/elektrische-wagens/r4-e-tech-electric/aandrijfsysteem.html
# Scenic https://www.renault.ie/cars/scenic-e-tech-electric/motorization.html
# Kangoo E-Tech https://nl.renault.be/elektrische-wagens/kangoo-e-tech-electric.html
_TRIMS: list[tuple[set[str], str, float]] = [
    ({"4", "5"}, "comfort range", 52),
    ({"4", "5"}, "urban range", 40),
    ({"scenic", "scenic e tech"}, "long range", 87),
    ({"scenic", "scenic e tech"}, "comfort range", 60),
    ({"megane", "megane e tech"}, "optimum charge", 60),
]


def _kwh_in(text: str) -> float | int | None:
    for m in _KWH.finditer(text or ""):
        v = _num(m.group(1))
        if v is not None and 5 <= v <= 150:
            return v
    return None


def battery_capacity(rec: dict[str, Any]) -> tuple[float | int | None, str | None]:
    """(kWh, source): "site", then "title"/"description" text, then Renault "trim" name."""
    v = _num(_g(rec, "battery", "type"))
    if v:
        return v, "site"
    version = str(_g(rec, "version", "label") or "")
    description = str(rec.get("description") or "")
    model = norm(_g(rec, "model", "label"))
    if v := _kwh_in(version):
        return v, "title"
    if model.startswith("megane") and (m := _MEGANE_EV.search(version)):
        return int(m.group(1)), "title"
    if v := _kwh_in(description):
        return v, "description"
    if norm(_g(rec, "brand", "label")) != "renault":
        return None, None
    text = norm(f"{version} {description}")
    for models, trim, kwh in _TRIMS:
        if model in models and trim in text:
            return kwh, "trim"
    # Kangoo E-Tech has one 45 kWh battery; newer "comfort range" versions are unverified.
    if model in {"kangoo", "kangoo e tech"} and "range" not in text and ("e tech" in text or "electric" in text):
        return 45, "trim"
    return None, None


def battery(rec: dict[str, Any]) -> dict[str, Any] | None:
    b = rec.get("battery")
    b = b if isinstance(b, dict) else {}
    kwh, source = battery_capacity(rec)
    if not b and kwh is None:
        return None
    leasing = b.get("leasingMode")
    return {
        "capacity_kwh": kwh,
        "capacity_source": source,
        "usable_capacity_kwh": _num(b.get("batteryCapacity")),
        "soh_pct": _num(b.get("soh")),
        "soh_label": b.get("sohLabel"),
        "soh_updated": b.get("updateDateSoh"),
        # Dealer-entered; values like 51.5 occur, so drop anything implausible for an EV.
        "range_km": r if (r := _num(b.get("autonomy"))) and r >= 80 else None,
        "ownership": {"B": "bought (battery included)", "L": "battery lease"}.get(str(leasing), leasing),
    }


# "DISPO 25/04/27", "disponible à partir du 01/06/2027", "Beschikbaar vanaf 15/03/2027",
# "leverbaar vanaf 2-4-2027", "Levering: 20/01/2027".
_AVAIL = re.compile(
    r"(?:dispo\w*|beschikbaar|leverbaar|levering)\s*:?\s*"
    r"(?:(?:le|au|vanaf|op|à\s+partir\s+du|a\s+partir\s+du|from)\s+)?"
    r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b",
    re.I,
)


def availability(*texts: str) -> tuple[str | None, str | None]:
    """(ISO date, matched text) for the first availability date in the given texts."""
    for text in texts:
        for m in _AVAIL.finditer(text or ""):
            d, mo, y = (int(g) for g in m.groups())
            y = y + 2000 if y < 100 else y
            try:
                return date(y, mo, d).isoformat(), m.group(0)
            except ValueError:
                continue
    return None, None


def summarize(rec: dict[str, Any]) -> dict[str, Any]:
    pid = str(rec.get("productId"))
    version = _g(rec, "version", "label")
    avail, avail_text = availability(str(version or ""), str(rec.get("description") or ""))
    bat = battery(rec) or {}
    w = warranty(rec) or {}
    d = dealer(rec)
    return {
        "id": pid,
        "brand": _g(rec, "brand", "label"),
        "model": _g(rec, "model", "label"),
        "version": version,
        "fuel": _g(rec, "energy", "label"),
        "price_eur": price(rec),
        "year": year(rec),
        "first_registration": rec.get("firstRegistrationDate"),
        "km": _num(rec.get("mileage")),
        "power_hp": _num(_g(rec, "engine", "powerOutputHp")),
        "gearbox": _g(rec, "transmission", "label"),
        "body": _g(rec, "bodyType", "label"),
        "color": _g(rec, "colorMarketing", "label"),
        "battery_kwh": bat.get("capacity_kwh"),
        "battery_kwh_source": bat.get("capacity_source"),
        "battery_soh_pct": bat.get("soh_pct"),
        "warranty": w.get("label"),
        "reserved": bool(rec.get("reserved")),
        "available_from": avail,
        "available_from_text": avail_text,
        "dealer": {k: d[k] for k in ("name", "postcode", "city")},
        "url": car_url(pid),
    }


# --------------------------------------------------------- equipment flags

_FLAGS = {
    "heat_pump": re.compile(r"warmtepomp|heat\s*-?pump|pompe\s+[aà]\s+chaleur|w[aä]rmepumpe", re.I),
    "tow_hitch": re.compile(r"trekhaak|attelage|tow\s*(bar|hitch)|anh[aä]ngerkupplung|crochet", re.I),
    "camera_360": re.compile(
        r"(camera|cam[eé]ra|cam\b|view|vision|zicht|multiview)[^\n.;|]{0,25}360|360\s*°?[^\n.;|]{0,25}(camera|cam[eé]ra|cam\b|view|vision|zicht)|around\s*view",
        re.I,
    ),
}


def _labels(items: Any) -> list[str]:
    out = []
    for e in items or []:
        if isinstance(e, dict):
            s = e.get("label") or e.get("description")
            if s:
                out.append(str(s).strip())
        elif isinstance(e, str):
            out.append(e.strip())
    return out


def equipment_flags(lines: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, rx in _FLAGS.items():
        hits = [ln for ln in lines if rx.search(ln)]
        # True when listed; None = not mentioned (absence on this site is not proof).
        out[name] = True if hits else None
        out[f"{name}_evidence"] = hits[:5]
    return out


# Equipment that Renault lists as standard for a trim. Only used as a separate,
# labelled hint when the dealer did not list the item; never as evidence.
_R5_LIST = "https://cdn.group.renault.com/ren/nl/brochures-en-prijslijsten/prijslijsten/renault5-prijslijst.pdf.asset.pdf/38160bb885.pdf"
_R5_2024 = "https://www.autoliefhebbers.be/2024/05/23/renault-5-e-tech-electric-eerste-twee-versies-kunnen-besteld-worden/"
_R4_LIST = "https://cdn.group.renault.com/ren/nl/brochures-en-prijslijsten/prijslijsten/renault4-prijslijst.pdf.asset.pdf/7751fd6ff2.pdf"
_LIKELY: list[tuple[str, tuple[str, ...], str, str, str]] = [
    ("5", ("techno", "iconic", "roland garros"), "heat_pump",
     "standard on Renault 5 techno, iconic cinq and Roland-Garros since launch", f"{_R5_LIST} {_R5_2024}"),
    ("4", ("evolution", "techno", "iconic"), "heat_pump", "standard on every Renault 4 trim", _R4_LIST),
    ("4", ("iconic",), "camera_360", "360° around view camera standard on Renault 4 iconic", _R4_LIST),
]


def likely_equipment(rec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if norm(_g(rec, "brand", "label")) != "renault":
        return {}
    model = norm(_g(rec, "model", "label"))
    version = f" {norm(_g(rec, 'version', 'label'))} "
    out: dict[str, dict[str, Any]] = {}
    for m, trims, item, basis, source in _LIKELY:
        if model == m and any(f" {t} " in version for t in trims):
            out[item] = {"value": True, "basis": f"{basis} (Renault price list; trim from the title)", "source": source}
    return out


def detail(rec: dict[str, Any]) -> dict[str, Any]:
    base = summarize(rec)
    equipment = _labels(rec.get("equipments"))
    options = _labels(rec.get("options")) + _labels(rec.get("accessories")) + _labels(rec.get("customizations"))
    description = str(rec.get("description") or "")
    lines = equipment + options + [str(base.get("version") or "")] + description.splitlines()
    orig = _num(_g(rec, "originalPrices", 0, "priceWithTaxes"))
    base.update(
        {
            "vin": rec.get("vin"),
            "price_excl_vat_eur": _num(_g(rec, "prices", 0, "priceWithoutTaxes")),
            "original_price_eur": orig,
            "vat_deductible": rec.get("isTaxDeductible"),
            "co2_g_km": _num(rec.get("co2")),
            "power_kw": _num(_g(rec, "engine", "mainPowerOutput")),
            "upholstery": " ".join(
                x for x in (_g(rec, "saddlery", "matter", "label"), _g(rec, "saddlery", "color", "label")) if x
            )
            or None,
            "accident_free": (not rec["hasCollision"]) if isinstance(rec.get("hasCollision"), bool) else None,
            "battery": battery(rec),
            "warranty": warranty(rec),
            "dealer": dealer(rec),
            "published": rec.get("publicationDate"),
            "web_reservable": not rec.get("notWebReservable") and not any(
                _g(w, "code") == "WEB_RESERVATION_NOT_AVAILABLE" for w in rec.get("warnings") or []
            ),
            "equipment": equipment,
            "options": options,
            "description": description or None,
            "images": [
                r.get("url")
                for a in (rec.get("assets") or [])[:6]
                if isinstance(a, dict) and a.get("assetType") == "picture"
                for r in a.get("renditions") or []
                if isinstance(r, dict) and r.get("resolutionType") == "large"
            ],
        }
    )
    base.update(equipment_flags(lines))
    base["likely_equipment"] = {k: v for k, v in likely_equipment(rec).items() if base[k] is None}
    if not equipment and not options:
        base["equipment_note"] = "the dealer listed no equipment for this car; flags can only come from the title/description"
    return base
