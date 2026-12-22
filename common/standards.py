from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from .conversion import Conversion


CONVERSION = Conversion()

# 3 Participant Standards used for sectional -> regional advancement.
# Values are year-specific and keyed by the season start year.
_STATE_STANDARD_VALUES = {
2023: {
        "Boys": {
            "4 x 800 Relay": "7:59.60",
            "110 Hurdles": "14.87",
            "100 Meters": "10.99",
            "1600 Meters": "4:18.20",
            "4 x 100 Relay": "42.50",
            "400 Meters": "49.36",
            "300 Hurdles": "39.46",
            "800 Meters": "1:55.14",
            "200 Meters": "22.20",
            "3200 Meters": "9:16.13",
            "4 x 400 Relay": "3:22.31",
            "Discus": "159' 10\"",
            "Shot Put": "55' 0.25\"",
            "Long Jump": "22' 1\"",
            "High Jump": "6' 5\"",
            "Pole Vault": "14' 4\"",
        },
        "Girls": {
            "4 x 800 Relay": "9:27.75",
            "100 Hurdles": "14.96",
            "100 Meters": "12.27",
            "1600 Meters": "5:00.75",
            "4 x 100 Relay": "48.50",
            "400 Meters": "58.04",
            "300 Hurdles": "45.56",
            "800 Meters": "2:15.55",
            "200 Meters": "25.26",
            "3200 Meters": "10:51.97",
            "4 x 400 Relay": "3:59.12",
            "Discus": "126' 2\"",
            "Shot Put": "40' 10.5\"",
            "Long Jump": "17' 11.25\"",
            "High Jump": "5' 4\"",
            "Pole Vault": "11' 6\"",
        },
    },
    2024: {
        "Boys": {
            "4 x 800 Relay": "7:57.93",
            "110 Hurdles": "14.84",
            "100 Meters": "10.99",
            "1600 Meters": "4:17.64",
            "4 x 100 Relay": "42.45",
            "400 Meters": "49.16",
            "300 Hurdles": "39.46",
            "800 Meters": "1:54.87",
            "200 Meters": "22.19",
            "3200 Meters": "9:13.17",
            "4 x 400 Relay": "3:22.61",
            "Discus": "163' 0\"",
            "Shot Put": "56' 2.75\"",
            "Long Jump": "22' 0.5\"",
            "High Jump": "6' 4\"",
            "Pole Vault": "14' 6\"",
        },
        "Girls": {
            "4 x 800 Relay": "9:26.01",
            "100 Hurdles": "14.91",
            "100 Meters": "12.24",
            "1600 Meters": "5:00.45",
            "4 x 100 Relay": "48.46",
            "400 Meters": "58.17",
            "300 Hurdles": "45.78",
            "800 Meters": "2:15.53",
            "200 Meters": "25.40",
            "3200 Meters": "10:52.34",
            "4 x 400 Relay": "3:59.20",
            "Discus": "124' 6\"",
            "Shot Put": "41' 4.25\"",
            "Long Jump": "18' 0.75\"",
            "High Jump": "5' 4\"",
            "Pole Vault": "11' 6\"",
        },
    },
    2025: {
        "Boys": {
            "4 x 800 Relay": "7:56.28",
            "110 Hurdles": "14.77",
            "100 Meters": "11.01",
            "1600 Meters": "4:16.70",
            "4 x 100 Relay": "42.44",
            "400 Meters": "49.07",
            "300 Hurdles": "39.35",
            "800 Meters": "1:55.21",
            "200 Meters": "22.21",
            "3200 Meters": "9:10.91",
            "4 x 400 Relay": "3:21.92",
            "Discus": "161' 4\"",
            "Shot Put": "56' 4\"",
            "Long Jump": "21' 11.5\"",
            "High Jump": "6' 5\"",
            "Pole Vault": "14' 6\"",
        },
        "Girls": {
            "4 x 800 Relay": "9:23.63",
            "100 Hurdles": "14.81",
            "100 Meters": "12.24",
            "1600 Meters": "4:58.87",
            "4 x 100 Relay": "48.41",
            "400 Meters": "57.44",
            "300 Hurdles": "45.44",
            "800 Meters": "2:14.68",
            "200 Meters": "25.34",
            "3200 Meters": "10:47.57",
            "4 x 400 Relay": "3:58.35",
            "Discus": "127' 3\"",
            "Shot Put": "41' 9.25\"",
            "Long Jump": "18' 0.25\"",
            "High Jump": "5' 4\"",
            "Pole Vault": "11' 3\"",
        },
    },
    2026: {
        "Boys": {
            "4 x 800 Relay": "7:55.14",
            "110 Hurdles": "14.62",
            "100 Meters": "10.97",
            "1600 Meters": "4:15.49",
            "4 x 100 Relay": "42.36",
            "400 Meters": "48.87",
            "300 Hurdles": "39.10",
            "800 Meters": "1:55.30",
            "200 Meters": "22.15",
            "3200 Meters": "9:09.20",
            "4 x 400 Relay": "3:21.72",
            "Discus": "165' 8\"",
            "Shot Put": "56' 3.25\"",
            "Long Jump": "22' 3\"",
            "High Jump": "6' 6\"",
            "Pole Vault": "14' 9\"",
        },
        "Girls": {
            "4 x 800 Relay": "9:20.44",
            "100 Hurdles": "14.87",
            "100 Meters": "12.23",
            "1600 Meters": "4:57.56",
            "4 x 100 Relay": "48.05",
            "400 Meters": "57.39",
            "300 Hurdles": "45.07",
            "800 Meters": "2:13.68",
            "200 Meters": "25.20",
            "3200 Meters": "10:45.74",
            "4 x 400 Relay": "3:57.56",
            "Discus": "130' 6\"",
            "Shot Put": "41' 6.75\"",
            "Long Jump": "18' 0\"",
            "High Jump": "5' 5\"",
            "Pole Vault": "11' 3\"",
        },
    },
}

DEFAULT_STATE_STANDARD_YEAR = 2026


@lru_cache(maxsize=None)
def standards_fingerprint(year: int | None = None, gender: str | None = None) -> str:
    """SHA-256 of the standards the precomputed data was built with.

    The cuts, qualifier lists and cards in dashboard_cache.db depend on these
    values as much as on Track.db, so the cache's fingerprints fold this in: a
    corrected standard marks the cache stale just as a corrected mark does.

    No arguments: every season's table plus the default year (the whole-cache
    stamp). With a year and gender: just that season's values (the per-season
    report stamps), so correcting 2023's standards does not flag 2026's reports.
    Hashes the values, not the file, so editing a comment changes nothing.
    """
    if year is None:
        scope = {"default_year": DEFAULT_STATE_STANDARD_YEAR, "values": _STATE_STANDARD_VALUES}
    else:
        clean_gender = (gender or "").strip().title()
        scope = _STATE_STANDARD_VALUES.get(_resolve_standard_year(year), {}).get(clean_gender)
    canonical = json.dumps(scope, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_field_event(event_name: str) -> bool:
    return event_name in {"High Jump", "Long Jump", "Shot Put", "Discus", "Pole Vault"}


def _resolve_standard_year(year: int | None) -> int | None:
    """Which season's standards apply. The one policy every page uses: a listed
    season uses its own table, and a season with no table has no standard
    (None) -- a guessed standard would be shown as fact. Each new season's
    standards go into _STATE_STANDARD_VALUES above. No year at all means the
    current rules (DEFAULT_STATE_STANDARD_YEAR)."""
    try:
        parsed_year = int(year) if year is not None else DEFAULT_STATE_STANDARD_YEAR
    except (TypeError, ValueError):
        parsed_year = DEFAULT_STATE_STANDARD_YEAR

    if parsed_year in _STATE_STANDARD_VALUES:
        return parsed_year
    return None


def get_state_standard(gender: str, event_name: str, year: int | None = None) -> float | None:
    resolved_year = _resolve_standard_year(year)
    clean_gender = (gender or "").strip().title()
    year_values = _STATE_STANDARD_VALUES.get(resolved_year, {})
    if clean_gender not in year_values:
        return None

    raw_value = year_values[clean_gender].get(event_name)
    if raw_value is None:
        return None

    if _is_field_event(event_name):
        return CONVERSION.distance_to_inches(raw_value)

    return CONVERSION.time_to_seconds(raw_value)


def get_state_standard_display(gender: str, event_name: str, year: int | None = None) -> str | None:
    resolved_year = _resolve_standard_year(year)
    clean_gender = (gender or "").strip().title()
    year_values = _STATE_STANDARD_VALUES.get(resolved_year, {})
    if clean_gender not in year_values:
        return None
    text = year_values[clean_gender].get(event_name)
    if text is None or "'" not in text:
        return text
    # Written here as IHSAA publishes them (55' 0.25"); shown in the site's
    # mark format (55-0.25).
    feet, inches = text.replace('"', '').split("'")
    return f"{feet.strip()}-{inches.strip()}"


def meets_state_standard(result2: float, gender: str, event_name: str, event_type: str, year: int | None = None) -> bool:
    standard = get_state_standard(gender, event_name, year=year)
    if standard is None:
        return False

    if event_type == "Field":
        return result2 >= standard
    return result2 <= standard
