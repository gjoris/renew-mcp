# renew-mcp

[![tests](https://github.com/gjoris/renew-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gjoris/renew-mcp/actions/workflows/tests.yml?query=branch%3Amain)
[![live canary](https://github.com/gjoris/renew-mcp/actions/workflows/canary.yml/badge.svg)](https://github.com/gjoris/renew-mcp/actions/workflows/canary.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25%20lines%20%2B%20branches-brightgreen)](https://github.com/gjoris/renew-mcp/blob/main/pyproject.toml)
[![release](https://img.shields.io/github/v/release/gjoris/renew-mcp)](https://github.com/gjoris/renew-mcp/releases/latest)
[![python](https://img.shields.io/badge/python-%E2%89%A53.12-blue)](https://github.com/gjoris/renew-mcp/blob/main/pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/renew-mcp)](https://github.com/gjoris/renew-mcp/blob/main/LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for **Renew Belgium** —
<https://nl-be.renew.auto>, the used-car programme of Renault Group dealers (Renault, Dacia,
Alpine; traded-in cars of other brands show up too).

It reads the public, server-rendered pages of the site. The stock is embedded in each page as
`window.APP_STATE=JSON.parse("…")`; the server decodes that string as JSON. No login, no
browser, no JavaScript is ever executed.

## Tools

| Tool | What it does |
| --- | --- |
| `search_cars` | Filters: `brand`, `model`, `fuel` (`elektrisch`, `benzine`, `diesel`, `hybride`, `lpg`), `price_min`/`price_max`, `year_min`/`year_max`, `km_max`, `postcode` + `radius_km`, `limit`. Returns price, year, km, battery kWh and state of health, warranty label, dealer, `distance_km` and the details URL. |
| `get_car` | One car by id (`VEH_442712437`, `442712437` or the details URL): full equipment list, flags `heat_pump`, `tow_hitch`, `camera_360` (with the lines that triggered them), battery (capacity, SoH, bought or leased), Renew warranty (e.g. "Renew start 12 maanden"), accident history, dealer address/phone, reservation status. |

Brand, model, fuel, price and mileage are passed to the site's own filters; year and radius are
applied locally. Every filter is also re-checked locally. `model` ignores brand words and
"E-Tech", and `R5` means model `5`.

Example: electric Renaults within 50 km of 2590 Berlaar (28 Dec 2026: 31 cars, including two
Renault 5 52 kWh at Group Pashuysen Aarschot for € 34,300 and € 34,850).

```json
{"brand": "Renault", "fuel": "elektrisch", "postcode": "2590", "radius_km": 50}
```

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12.

```bash
git clone https://github.com/gjoris/renew-mcp.git ~/Development/renew-mcp
cd ~/Development/renew-mcp && uv sync
claude mcp add --scope user renew -- uv run --directory ~/Development/renew-mcp renew-mcp
```

Settings (environment variables):

| Variable | Default | Meaning |
| --- | --- | --- |
| `RENEW_MIN_INTERVAL_S` | `1.2` | Seconds between requests (never below 1). |
| `RENEW_CACHE_TTL_S` | `900` | How long a cached page counts as fresh (memory and disk). |
| `RENEW_CACHE_DIR` | `$XDG_CACHE_HOME/renew-mcp` or `~/.cache/renew-mcp` | Disk cache; `off` or empty disables it. |
| `RENEW_STALE_MAX_S` | `86400` | Max age of a cached page served when the site fails. |
| `RENEW_MAX_PAGES` | `60` | Max list pages (24 cars each) per search. |

## Politeness and safety

- One request at a time, at least 1 s apart.
- Pages are cached in memory and on disk, so a new MCP session doesn't fetch again. When the site
  fails (network error, 403/429, 5xx), a cached copy up to a day old is served instead. A 404
  (sold car) is never answered from the cache. Files older than that are removed at start-up.
- A search with fuel or brand reads a few pages (electric: 96 cars = 4 pages). Without filters
  the whole national stock (~1,170 cars, ~49 pages) takes about a minute.
- Downloaded content is untrusted. It is only parsed as JSON, and the results are re-checked.

## What is fragile

- **Page structure.** Everything depends on `window.APP_STATE=JSON.parse("…")`, the list slice
  with `data.totalElements` and `page.data.productParams.data` on a details page. If Renault's
  site framework changes these, parsing fails with a clear error.
- **Filter names** such as `energy.groupLabel.raw`, `brand.label.raw`, `model.label.raw`,
  `prices.customerDisplayPrice=min-max`, `mileage=min-max` and `page` (1-based) are undocumented.
- **National stock only.** The site always adds `eligiblePlatforms[platform==NATIONAL]` to its
  query and ignores URL parameters that try to change it (tested on 28 Dec 2026). The other
  platforms in the data are `DWS`: individual dealer websites, scoped by the dealer's short name.
  There is also `ALPINE`, the Alpine brand site, which has no used-car section in Belgium.
  `PARTNER` and `CARE_MAKERS` are not public storefronts. Alpine cars that are national-eligible
  (11 electric on 28 Dec 2026) are included. A car that a dealer only shows on its own website
  is not.
- **Equipment is dealer-entered and often empty.** A flag is `true` only when a line mentions it.
  `null` means "not listed", not "not present". Heat pumps are rarely listed. When a flag is
  `null`, `likely_equipment` can add a separate hint taken from Renault's price lists for the trim
  in the title. That covers the heat pump on Renault 5 techno/iconic cinq/Roland-Garros and on
  every Renault 4, and the 360° camera on Renault 4 iconic. Each hint has its `basis` and
  `source`. It is not proof: price lists change per model year, and the trim comes from the
  dealer's title.
- **Prices** are Renew's. The same car can be listed at another price elsewhere (e.g. R5 Aarschot:
  € 34,300 on Renew, € 30,550 on AutoScout24).
- **Battery data** (capacity, SoH, range) comes from dealer/battery records. When the site gives
  no capacity, it is taken from the title ("42 kWh", Megane "EV60"), then from the description
  ("Batterij: 89 kWh"; consumption such as "kWh/100 km" is ignored), and for Renault R4, R5,
  Scenic, Megane and Kangoo E-Tech from the trim name ("comfort range" → 52 kWh on R4/R5, 60 kWh
  on Scenic). `battery_kwh_source` says which (`site`, `title`, `description`, `trim`). Text
  values are dealer-entered. For BYD, Twizy/Duo, Trafic and Master E-Tech it often stays `null`.
  Implausible ranges (< 80 km) are dropped.
- **Availability** sometimes only appears in the title or the description, as "DISPO 25/04/27",
  "disponible à partir du 01/06/2027", "beschikbaar vanaf 15/03/2027", "leverbaar vanaf …" or
  "levering: …". It is returned as `available_from` (ISO date) with the matched
  `available_from_text`. Dates written out in words are not recognised. `reserved` is the
  site's own flag.
- Sold cars disappear: `get_car` then reports "not found".

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow: test first (BDD scenarios in
`tests/features`, unit tests next to them), 100% line and branch coverage enforced, Conventional
Commits, and the release process. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

```bash
uv run pytest                      # unit + BDD tests on saved fixtures, 100% coverage gate
uv run python scripts/smoke_stdio.py   # live test over stdio (hits the site)
uv run python scripts/canary.py        # live structure check, independent of stock
```

GitHub Actions runs the tests on every push and pull request. Every Monday it also runs
`scripts/canary.py` against the live site; if that fails, it opens an issue "Live canary failed"
(or comments on the open one).

## Licence and data

Code: MIT. Postcode coordinates: © [GeoNames](https://www.geonames.org/), CC BY 4.0. Car data
belongs to Renault Group and its dealers. This project is not affiliated with Renault.
