# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-28

First stable release.

### Added

- `search_cars`: brand, model, fuel, price, year, km and postcode + radius filters over the
  national Renew Belgium stock. Brand, model, fuel, price and km are filtered by the site itself.
- `get_car`: equipment, flags for heat pump, tow hitch and 360° camera with evidence, battery
  (capacity, state of health, bought/leased), Renew warranty, dealer and reservation status.
- Battery capacity derived from the title, the description or the Renault trim when the site has
  none, with `battery_kwh_source` (#2).
- `likely_equipment` hints from Renault price lists when the dealer listed nothing (#1).
- A model that covers several site values ("Kangoo", "Kangoo Z.E.") is queried once per value (#4).
- Disk cache with stale-if-error (#6).
- `available_from` / `available_from_text` from French and Dutch availability text (#7).
- CI tests with a 100% line and branch coverage gate, a weekly live canary (#5), BDD scenarios
  and a tag-driven release workflow.

### Notes

- Only the national platform is reachable; see the README (#3).

[Unreleased]: https://github.com/gjoris/renew-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/gjoris/renew-mcp/releases/tag/v1.0.0
