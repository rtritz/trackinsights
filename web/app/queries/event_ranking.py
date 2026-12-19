"""Where one mark stands against everyone else's.

Named event_ranking to keep it apart from program_rankings beside it, which
ranks whole programs statewide. The two were once `ranking.py` and `rankings.py`
-- one letter apart, and imported all over the package.

Two related jobs. Ranking a mark within a field -- a school, a sectional, the
whole state -- with the competition rules that govern ties, and estimating
where a mark would have landed. Both read the same postseason rows and both
have to agree with how a meet was actually scored, so they live together
rather than beside the features that call them.

Depends on formatting for display and on shared for the row helpers; nothing
here is imported back by either.
"""
from collections import defaultdict
from functools import lru_cache
from math import ceil, floor
from statistics import median
from typing import Any, Dict, List

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from common import advancement
from common.standards import get_state_standard

from .. import db
from ..models import Athlete, AthleteResult, Event, Meet, RelayResult, School
from .formatting import (
    _format_place_label,
    _format_sectional_name,
    _format_sectional_result,
    _format_mark,
    _format_result_display,
    _safe_int,
)
from .shared import (
    CONVERSION,
    SPRINT_DNQ_EVENTS,
    _choose_result_entry,
    _count_result_types,
    _get_event_types_map,
    _is_lower_better,
    _is_valid_postseason_mark,
)


# Cached (cleared with the other query caches when Track.db changes): each
# filter change re-ran a full read of the event's marks (86-150ms). The
# entries are read-only to callers; their ORM rows are eagerly loaded, so they
# stay readable after the request's session ends.
@lru_cache(maxsize=256)
def get_event_leaderboard(
    event_name, gender, meet_type=None, year=None, limit=50, include_duplicates=False
):
    """Return ranked postseason marks, keeping one best mark per entrant by default.

    Each entry also carries its display `mark` (a hand time keeps its "h"),
    `is_field`, and its `rank` (_rank_leaderboard: equal marks share a rank,
    unless both came from the same final, where that meet's places -- which
    already reflect misses in the jumps -- decide)."""
    event_type = _get_event_types_map().get(event_name, "Track")
    entries = _event_leaderboard_entries(
        event_name, gender, meet_type=meet_type, year=year, limit=limit,
        include_duplicates=include_duplicates,
    )
    return _rank_leaderboard(entries, event_type)


def _rank_leaderboard(entries, event_type):
    """Competition ranks for a sorted leaderboard (1, 2, 2, 4).

    Marks from different meets can't be separated -- the misses tiebreak in
    the jumps only applies within one competition -- so equal marks share a
    rank. The exception is two equal marks from the same final: the meet's
    places (which account for misses) already ordered them, so an entry
    placed behind another from its own final ranks behind it.
    """
    field = event_type == "Field"
    display_type = "Field" if field else "Track"

    def final_place(entry):
        result = entry["result"]
        place = getattr(result, "place", None)
        is_final = getattr(result, "result_type", "Final") == "Final"   # relays: finals only
        return (result.meet_id, place) if is_final and place and place > 0 else None

    ranked, i = [], 0
    while i < len(entries):
        j = i
        while j + 1 < len(entries) and entries[j + 1]["result_value"] == entries[i]["result_value"]:
            j += 1
        group = entries[i:j + 1]
        keys = [final_place(e) for e in group]
        beaten = []
        for k, key in enumerate(keys):
            # How many in this group placed ahead of it in its own final.
            beaten.append(sum(1 for other in keys
                              if key and other and other[0] == key[0] and other[1] < key[1]))
        order = sorted(range(len(group)), key=lambda k: (beaten[k], k))
        for k in order:
            entry = dict(group[k])
            result = entry["result"]
            entry["rank"] = i + 1 + beaten[k]
            entry["is_field"] = field
            entry["mark"] = _format_mark(entry["result_value"], display_type, getattr(result, "result", None))
            ranked.append(entry)
        i = j + 1
    return ranked


def _event_leaderboard_entries(
    event_name, gender, meet_type=None, year=None, limit=50, include_duplicates=False
):
    """Sorted postseason marks, one best mark per entrant by default."""
    event_type = _get_event_types_map().get(event_name, "Track")
    lower_is_better = _is_lower_better(event_type)
    if event_type == "Relay":
        query = (
            RelayResult.query
            .join(Meet, RelayResult.meet_id == Meet.meet_id)
            .join(School, RelayResult.school_id == School.school_id)
            .options(
                joinedload(RelayResult.school),
                joinedload(RelayResult.meet),
            )
            .filter(
                RelayResult.event == event_name,
                RelayResult.result2.isnot(None),
                RelayResult.result2 > 0,
                RelayResult.result2 < 9999,
                Meet.gender == gender,
                Meet.meet_type.in_(("Sectional", "Regional", "State")),
            )
        )
        if meet_type:
            query = query.filter(Meet.meet_type == meet_type)
        if year is not None:
            query = query.filter(Meet.year == year)

        rows = query.all()
        if not include_duplicates:
            best_by_school = {}
            for result in rows:
                existing = best_by_school.get(result.school_id)
                better_mark = existing is None or (
                    result.result2 < existing.result2
                    if lower_is_better
                    else result.result2 > existing.result2
                )
                if better_mark:
                    best_by_school[result.school_id] = result
            rows = list(best_by_school.values())

        return [
            {"result": result, "result_value": float(result.result2)}
            for result in sorted(
                rows,
                key=lambda result: (
                    result.result2 if lower_is_better else -result.result2,
                    (result.school.school_name or "").lower(),
                    result.meet_id,
                ),
            )[:limit]
        ]

    query = (
        AthleteResult.query
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Athlete, AthleteResult.athlete_id == Athlete.athlete_id)
        .options(
            joinedload(AthleteResult.athlete).joinedload(Athlete.school),
            joinedload(AthleteResult.meet),
        )
        .filter(
            AthleteResult.event == event_name,
            AthleteResult.result2.isnot(None),
            AthleteResult.result2 > 0,
            AthleteResult.result2 < 9999,
            Athlete.gender == gender,
            Meet.meet_type.in_(("Sectional", "Regional", "State")),
        )
    )
    if meet_type:
        query = query.filter(Meet.meet_type == meet_type)
    if year is not None:
        query = query.filter(Meet.year == year)

    rows = query.all()
    if include_duplicates:
        return sorted(
            ({"result": result, "result_value": result.result2} for result in rows),
            key=lambda entry: (
                entry["result_value"] if lower_is_better else -entry["result_value"],
                (entry["result"].athlete.last or "").lower(),
                (entry["result"].athlete.first or "").lower(),
                entry["result"].meet_id,
                entry["result"].result_type != "Final",
            ),
        )[:limit]

    best_by_athlete = {}
    for result in rows:
        existing = best_by_athlete.get(result.athlete_id)
        if existing is not None:
            better_mark = (
                result.result2 < existing["result_value"]
                if lower_is_better
                else result.result2 > existing["result_value"]
            )
            if result.result2 == existing["result_value"]:
                meet_level_rank = {"Sectional": 1, "Regional": 2, "State": 3}
                current_meet = existing["result"].meet
                better_mark = (
                    meet_level_rank.get(result.meet.meet_type, 0),
                    result.result_type == "Final",
                    result.meet.year or 0,
                    result.meet_id,
                ) > (
                    meet_level_rank.get(current_meet.meet_type, 0),
                    existing["result"].result_type == "Final",
                    current_meet.year or 0,
                    existing["result"].meet_id,
                )
        else:
            better_mark = True
        if better_mark:
            best_by_athlete[result.athlete_id] = {
                "result": result,
                "result_value": result.result2,
            }

    return sorted(
        best_by_athlete.values(),
        key=lambda entry: (
            entry["result_value"] if lower_is_better else -entry["result_value"],
            (entry["result"].athlete.last or "").lower(),
            (entry["result"].athlete.first or "").lower(),
            entry["result"].meet_id,
        ),
    )[:limit]


# Cached: every event page and filter change read the whole event twice
# (~70ms). Read-only to callers; cleared with the other query caches.
@lru_cache(maxsize=64)
def _get_event_result_records(event_name, gender):
    event_type = _get_event_types_map().get(event_name, "Track")
    if event_type == "Relay":
        rows = (
            db.session.query(
                RelayResult.school_id.label("athlete_id"),
                School.school_name.label("school"),
                Meet.meet_type.label("meet_type"),
                Meet.year.label("year"),
                Meet.host.label("host"),
                Meet.meet_num.label("meet_num"),
                Event.event_type.label("event_type"),
                RelayResult.result.label("result"),
                RelayResult.result2.label("value"),
                RelayResult.place.label("place"),
            )
            .join(School, RelayResult.school_id == School.school_id)
            .join(Meet, RelayResult.meet_id == Meet.meet_id)
            .join(Event, RelayResult.event == Event.event)
            .filter(
                RelayResult.event == event_name,
                Meet.gender == gender,
                RelayResult.result2.isnot(None),
                RelayResult.result2 > 0,
                RelayResult.result2 < 9999,
                Meet.year.isnot(None),
                Meet.meet_type.in_(("Sectional", "Regional", "State")),
            )
            .all()
        )
        return [
            {
                "athlete_id": row.athlete_id,
                "first": "",
                "last": row.school or "",
                "school": row.school or "—",
                "meet_type": row.meet_type,
                "year": row.year,
                "host": row.host or "",
                "meet_num": row.meet_num,
                "event_type": row.event_type or "Relay",
                "result": row.result or f"{row.value:.2f}",
                "value": float(row.value),
                "result_type": "Final",
                "place": row.place,
            }
            for row in rows
        ]

    rows = (
        db.session.query(
            AthleteResult.athlete_id.label("athlete_id"),
            Athlete.first.label("first"),
            Athlete.last.label("last"),
            School.school_name.label("school"),
            Meet.meet_type.label("meet_type"),
            Meet.year.label("year"),
            Meet.host.label("host"),
            Meet.meet_num.label("meet_num"),
            Event.event_type.label("event_type"),
            AthleteResult.result.label("result"),
            AthleteResult.result2.label("value"),
            AthleteResult.result_type.label("result_type"),
            AthleteResult.place.label("place"),
        )
        .join(Athlete, AthleteResult.athlete_id == Athlete.athlete_id)
        .outerjoin(School, Athlete.school_id == School.school_id)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Event, AthleteResult.event == Event.event)
        .filter(
            AthleteResult.event == event_name,
            Athlete.gender == gender,
            AthleteResult.result2.isnot(None),
            AthleteResult.result2 > 0,
            AthleteResult.result2 < 9999,
            Meet.year.isnot(None),
            Meet.meet_type.in_(("Sectional", "Regional", "State")),
        )
        .all()
    )

    def row_dict(row):
        return {
            "athlete_id": row.athlete_id,
            "first": row.first or "",
            "last": row.last or "",
            "school": row.school or "—",
            "meet_type": row.meet_type,
            "year": row.year,
            "host": row.host or "",
            "meet_num": row.meet_num,
            "event_type": row.event_type or "Track",
            "result": row.result or f"{row.value:.2f}",
            "value": float(row.value),
            "result_type": row.result_type,
            "place": row.place,
        }

    return [row_dict(row) for row in rows]


def _best_event_records(records, key, lower_is_better):
    best = {}
    for record in records:
        bucket = key(record)
        current = best.get(bucket)
        better_mark = (
            record["value"] < current["value"]
            if lower_is_better
            else record["value"] > current["value"]
        ) if current is not None else False
        preferred_tie = (
            current is not None
            and record["value"] == current["value"]
            and record["result_type"] == "Final"
            and current["result_type"] != "Final"
        )
        if current is None or better_mark or preferred_tie:
            best[bucket] = record
    return list(best.values())


def _interpolated_percentile(values, percentile):
    position = (len(values) - 1) * percentile / 100
    lower = floor(position)
    upper = ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def _format_minutes_seconds(value):
    """Format seconds as M:SS, keeping sub-minute cutoff values below 1:00."""
    total_seconds = int(value) if value < 60 else int(value + 0.5)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes}:{seconds:02d}"


def _format_compact_time(value):
    """Format seconds using seconds below one minute, otherwise M:SS."""
    if value >= 60:
        return _format_minutes_seconds(value)
    return f"{value:.2f}"


def get_event_dashboard_analytics(event_name, gender, meet_type=None, year=None):
    """Summarize valid postseason results for one event and gender."""
    event_type = _get_event_types_map().get(event_name, "Track")
    lower_is_better = _is_lower_better(event_type)
    records = _get_event_result_records(event_name, gender)
    if not records:
        return {
            "years": [],
            "window": [],
            "distribution": {"labels": [], "counts": [], "focus_min": None, "focus_max": None},
            "percentiles": [],
            "advancement_ranges": {},
            "trend": {"years": [], "datasets": []},
            "event_type": event_type,
            "lower_is_better": lower_is_better,
            "unit_label": "sec" if lower_is_better else "in",
            "distribution_uses_minutes": False,
        }

    years = sorted({record["year"] for record in records})
    latest_season = years[-1]
    window_start = max(years[0], latest_season - 4)
    window_years = [year for year in years if window_start <= year <= latest_season]

    window_records = [
        record for record in records if record["year"] in window_years
    ]
    distribution_window = [year] if year is not None else window_years
    distribution_records = [
        record for record in records
        if record["year"] in distribution_window
        and (meet_type is None or record["meet_type"] == meet_type)
    ]
    athlete_season_bests = _best_event_records(
        distribution_records,
        lambda record: (record["athlete_id"], record["year"]),
        lower_is_better,
    )
    values = sorted(record["value"] for record in athlete_season_bests)
    percentile_rows = []
    distribution_labels = []
    distribution_counts = []
    distribution_max = None
    first_bin = None
    bin_width = None
    underflow_count = 0
    if values:
        for percentile in (25, 50, 75):
            value_percentile = 100 - percentile if lower_is_better else percentile
            value = _interpolated_percentile(values, value_percentile)
            display_value = round(value, 2)
            percentile_rows.append({
                "label": f"{percentile}th",
                "value": display_value,
                "display": (
                    _format_result_display(display_value, event_type)
                    if event_type == "Field"
                    else _format_compact_time(display_value)
                ),
            })

        distribution_min = _interpolated_percentile(values, 1)
        distribution_max = _interpolated_percentile(values, 99)
        value_range = distribution_max - distribution_min
        bin_width = (
            max(2, ceil(value_range / 15))
            if event_type == "Field"
            else max(0.2, ceil(value_range / 15 * 10) / 10)
        )
        first_bin = floor(distribution_min / bin_width) * bin_width
        last_bin = ceil(distribution_max / bin_width) * bin_width
        if last_bin <= first_bin:
            last_bin = first_bin + bin_width
        bin_count = max(1, round((last_bin - first_bin) / bin_width))
        distribution_counts = [0] * bin_count
        underflow_count = sum(value < first_bin for value in values)
        overflow_count = sum(value > last_bin for value in values)
        for value in values:
            if value < first_bin or value > last_bin:
                continue
            bin_index = min(int((value - first_bin) / bin_width), bin_count - 1)
            distribution_counts[bin_index] += 1

        def format_distribution_mark(value):
            if event_type == "Field":
                return f"{value:g}"
            if value >= 60:
                return _format_result_display(value, event_type)
            return f"{value:.1f}"

        for index in range(bin_count):
            start = first_bin + index * bin_width
            end = first_bin + (index + 1) * bin_width
            midpoint = (start + end) / 2
            distribution_labels.append(format_distribution_mark(midpoint))
        if underflow_count:
            distribution_labels.insert(0, f"<{format_distribution_mark(first_bin)}")
            distribution_counts.insert(0, underflow_count)
        if overflow_count:
            distribution_labels.append(f">{format_distribution_mark(last_bin)}")
            distribution_counts.append(overflow_count)

    # Cutoffs: for one season (the chosen one, else the latest), the slowest
    # mark that still qualified from each Regional -- a top-3 finisher (who
    # advances whatever the mark) or a mark that made the fill line (the
    # official rule, common/advancement.py: the state standard, then the next
    # best marks; FAT only). Shown as the range across the Regionals, so a
    # weaker Regional's easier way in shows. Into a Regional, each Regional's
    # four Sectionals share its open spots; into State, all eight Regionals
    # share one fill line, but top 3 at each Regional still get in.
    cutoff_year = year if year is not None else latest_season
    standard = get_state_standard(gender, event_name, cutoff_year)
    worse = (lambda x, y: x if x > y else y) if lower_is_better else (lambda x, y: x if x < y else y)

    def valid(r):
        return _is_valid_postseason_mark(r["value"], event_type)

    def slowest_in(groups, stage):
        """groups: {group: [final rows]} sharing one pool of open spots.
        Returns the slowest qualifying mark of each group."""
        pool = [r for rows in groups.values() for r in rows]
        autos = [(r["meet_num"], r["place"]) for r in pool if advancement.is_auto_place(r["place"])]
        fill_marks = [r["value"] for r in pool
                      if not advancement.is_auto_place(r["place"]) and valid(r) and advancement.is_fat(r["result"])]
        spots = advancement.open_spots(stage, cutoff_year, extra_autos=advancement.tied_auto_extra(autos))
        cut = advancement.rule_cut(fill_marks, spots, standard, lower_is_better)
        out = []
        for rows in groups.values():
            got_in = [r["value"] for r in rows if valid(r) and (
                advancement.is_auto_place(r["place"])
                or (advancement.is_fat(r["result"])
                    and advancement.advances(r["value"], cut, lower_is_better)))]
            if got_in:
                slowest = got_in[0]
                for v in got_in[1:]:
                    slowest = worse(slowest, v)
                out.append(slowest)
        return out

    season_finals = [r for r in records if r["year"] == cutoff_year and r["result_type"] == "Final"]
    regional_of = lambda r: (int(r["meet_num"]) - 1) // advancement.SECTIONALS_PER_REGIONAL + 1
    cuts_by_target = {"Regional": [], "State": []}
    by_regional_pool = defaultdict(lambda: defaultdict(list))
    for r in season_finals:
        if r["meet_type"] == "Sectional" and r["meet_num"]:
            by_regional_pool[regional_of(r)][r["meet_num"]].append(r)
    for pool in by_regional_pool.values():
        # One Regional's pool: its slowest qualifier, from any of its Sectionals.
        slowest = slowest_in(pool, advancement.SECTIONAL)
        if slowest:
            v = slowest[0]
            for x in slowest[1:]:
                v = worse(v, x)
            cuts_by_target["Regional"].append(v)
    state_groups = defaultdict(list)
    for r in season_finals:
        if r["meet_type"] == "Regional" and r["meet_num"]:
            state_groups[r["meet_num"]].append(r)
    if state_groups:
        cuts_by_target["State"] = slowest_in(state_groups, advancement.REGIONAL)

    advancement_ranges = {}
    for target_level, cuts in cuts_by_target.items():
        if not cuts:
            advancement_ranges[target_level] = None
            continue
        # Easiest and hardest line to make, in display order.
        easiest = max(cuts) if lower_is_better else min(cuts)
        hardest = min(cuts) if lower_is_better else max(cuts)
        cutoff_uses_minutes = event_type != "Field" and max(cuts) >= 60
        cutoff_formatter = (
            _format_minutes_seconds
            if cutoff_uses_minutes
            else lambda value: _format_result_display(value, event_type)
        )
        advancement_ranges[target_level] = {
            "low": round(hardest, 2),
            "high": round(easiest, 2),
            "low_display": cutoff_formatter(hardest),
            "high_display": cutoff_formatter(easiest),
            "single": len(cuts) == 1 or hardest == easiest,
            "unit": "min" if cutoff_uses_minutes else "sec" if event_type != "Field" else None,
            "count": len(cuts),
            "year": cutoff_year,
        }

    trend_bests = _best_event_records(
        records,
        lambda record: (record["athlete_id"], record["year"], record["meet_type"]),
        lower_is_better,
    )
    trend_levels = ("Sectional", "Regional", "State")
    trend_datasets = []
    # The meet-level tokens (--color-meet-* in static/css/input.css); the
    # page reads the live token values through TI.color, these are fallbacks.
    colors = {
        "Sectional": "#7c8799",
        "Regional": "#d65a7a",
        "State": "#8c0327",
    }
    for level in trend_levels:
        medians = []
        for year in years:
            level_values = [
                record["value"] for record in trend_bests
                if record["year"] == year and record["meet_type"] == level
            ]
            medians.append(round(median(level_values), 2) if level_values else None)
        trend_datasets.append({
            "label": level,
            "data": medians,
            "borderColor": colors[level],
            "backgroundColor": colors[level],
            "spanGaps": False,
            "tension": 0.25,
        })

    return {
        "years": years,
        "window": distribution_window,
        "distribution": {
            "labels": distribution_labels,
            "counts": distribution_counts,
            "bin_start": None if first_bin is None else round(first_bin, 4),
            "bin_width": bin_width,
            "has_underflow": underflow_count > 0,
            "focus_min": round(_interpolated_percentile(values, 1), 4) if values else None,
            "focus_max": round(_interpolated_percentile(values, 96), 4) if values else None,
        },
        "percentiles": percentile_rows,
        "advancement_ranges": advancement_ranges,
        "trend": {
            "years": years,
            "datasets": trend_datasets,
        },
        "event_type": event_type,
        "lower_is_better": lower_is_better,
        "unit_label": "sec" if lower_is_better else "in",
        "distribution_uses_minutes": (
            event_type != "Field"
            and distribution_max is not None
            and distribution_max >= 60
        ),
    }


def get_100m_dashboard_analytics(gender):
    """Preserve the 100m helper while dashboards share the generic calculation."""
    return get_event_dashboard_analytics("100 Meters", gender)


@lru_cache(maxsize=512)
def _event_best_marks(event_name, lower_is_better, min_year, school_id=None, gender=None):
    """((athlete_id, best mark), ...) for everyone in an event since min_year.

    Cached: an athlete dashboard ranks every event the athlete ran, and the
    statewide list for an event is the same for every athlete, so it was being
    rebuilt (a GROUP BY over every result in the event) on every dashboard.
    Cleared with the other query caches when Track.db changes.
    """
    aggregator = func.min if lower_is_better else func.max
    query = (
        db.session.query(
            AthleteResult.athlete_id,
            aggregator(AthleteResult.result2).label("best_value"),
        )
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Event, AthleteResult.event == Event.event)
        .join(Athlete, AthleteResult.athlete_id == Athlete.athlete_id)
        .filter(
            AthleteResult.result2.isnot(None),
            AthleteResult.result2 > 0,
            AthleteResult.result2 < 9999,
            Event.event == event_name,
            Event.event_type != "Relay",
            Meet.year.isnot(None),
            Meet.year >= min_year,
        )
    )
    if school_id is not None:
        query = query.filter(Athlete.school_id == school_id)
    if gender is not None:
        query = query.filter(Athlete.gender == gender)
    return tuple((row.athlete_id, row.best_value)
                 for row in query.group_by(AthleteResult.athlete_id).all()
                 if row.best_value is not None)


def _compute_rank_for_event(event_name, event_type, athlete_id, min_year, school_id=None, gender=None):
    """An athlete's rank by best mark (any round) among everyone in the event.

    NT/DNF/DQ marks (stored as 9999 seconds or 0 inches) are left out, and tied
    marks share a rank (1, 2, 2, 4), as everywhere else on the site.
    """
    lower_is_better = _is_lower_better(event_type)
    leaderboard = _event_best_marks(event_name, lower_is_better, min_year, school_id, gender)
    mine = next((value for ath_id, value in leaderboard if ath_id == athlete_id), None)
    if mine is None:
        return None
    # Competition rank: one more than the number of strictly better marks.
    rank = 1 + sum(1 for _ath_id, value in leaderboard
                   if (value < mine if lower_is_better else value > mine))

    return {
        "rank": rank,
        "total": len(leaderboard),
        "since_year": min_year,
    }


def _compute_cohort_ranking(entries, target_key, lower_is_better, filter_fn=None, limit=10):
    filter_fn = filter_fn or (lambda _item: True)
    filtered = [item for item in entries if filter_fn(item)]
    if not filtered:
        return None

    sorted_entries = sorted(
        filtered,
        key=lambda item: (
            item["result_value"],
            item["athlete_id"],
            item["meet_id"],
        ),
        reverse=not lower_is_better,
    )

    ranked_entries = []
    target_rank = None
    previous_value = None
    current_rank = 0

    for index, entry in enumerate(sorted_entries, start=1):
        value = entry["result_value"]
        if previous_value is None or value != previous_value:
            current_rank = index
            previous_value = value

        enriched = dict(entry)
        enriched["rank"] = current_rank
        enriched["is_target"] = (
            entry["athlete_id"] == target_key["athlete_id"]
            and entry["meet_id"] == target_key["meet_id"]
        )
        ranked_entries.append(enriched)

        if enriched["is_target"]:
            target_rank = current_rank

    if target_rank is None:
        return None

    return {
        "rank": target_rank,
        "total": len(ranked_entries),
        "top_results": _summarize_leaderboard(ranked_entries, limit=limit),
    }


def _summarize_leaderboard(entries, limit=10):
    summary = []
    seen = set()
    for entry in entries:
        key = (entry["athlete_id"], entry["meet_id"])
        if key in seen:
            continue
        seen.add(key)
        summary.append(
            {
                "athlete_id": entry["athlete_id"],
                "name": entry["full_name"],
                "school": entry["school_name"],
                "result": entry["result"],
                "result_value": entry["result_value"],
                "grade": entry["grade"],
                "rank": entry["rank"],
                "is_target": entry.get("is_target", False),
                "meet_id": entry["meet_id"],
                "meet_host": entry["meet_host"],
                "place": entry["place"],
            }
        )

    return summary


def estimate_event_rank(
    event_name: str,
    performance_value,
    *,
    gender: str,
    year: int,
    meet_type: str = "Sectional",
):
    """Project how a performance would place at every sectional in scope.

    Finals are always preferred for athletes who advanced; prelim marks are
    used for everyone else so the projection mirrors the legacy
    ``WhereDoIRank`` script.

    Both prelim and final performances are considered automatically with
    finals taking precedence when available.
    """

    event = Event.query.filter_by(event=event_name).one_or_none()
    if not event or not event.event_type:
        return None

    event_type = event.event_type
    normalized_value = _normalize_performance_input(performance_value, event_type)

    gender_filter = func.lower(Meet.gender) == (gender or "").strip().lower()
    raw_results = (
        db.session.query(
            AthleteResult.athlete_id.label("athlete_id"),
            AthleteResult.meet_id.label("meet_id"),
            AthleteResult.result2.label("result_value"),
            AthleteResult.result.label("result_text"),
            AthleteResult.result_type.label("result_type"),
            AthleteResult.place.label("place"),
            Meet.host.label("meet_host"),
            Meet.meet_num.label("meet_num"),
        )
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .filter(
            AthleteResult.event == event_name,
            AthleteResult.result2.isnot(None),
            Meet.meet_type == meet_type,
            gender_filter,
            Meet.year == year,
        )
    ).all()

    if not raw_results:
        return None

    lower_is_better = _is_lower_better(event_type)
    per_meet = {}
    for row in raw_results:
        meet_entry = per_meet.setdefault(
            row.meet_id,
            {
                "meet_id": row.meet_id,
                "host": row.meet_host,
                "meet_num": row.meet_num,
                "results": {},
            },
        )
        athlete_bucket = meet_entry["results"]
        candidate = {
            "athlete_id": row.athlete_id,
            "result_value": row.result_value,
            "result_text": row.result_text,
            "result_type": row.result_type,
            "place": row.place,
        }
        athlete_bucket[row.athlete_id] = _choose_result_entry(
            athlete_bucket.get(row.athlete_id), candidate, lower_is_better
        )

    sectional_results = []
    all_result_values = []
    for meet_data in per_meet.values():
        entries = list(meet_data["results"].values())
        if not entries:
            continue
        values = sorted(
            (entry["result_value"] for entry in entries),
            reverse=not lower_is_better,
        )
        all_result_values.extend(values)
        raw_place = _project_place(values, normalized_value, event_type, event_name)
        numeric_place = _safe_int(raw_place)
        sectional_results.append(
            {
                "meet_id": meet_data["meet_id"],
                "meet_num": meet_data["meet_num"],
                "sectional_name": _format_sectional_name(meet_data["host"], meet_data["meet_num"]),
                "projected_place": numeric_place,
                "projected_place_label": _format_place_label(raw_place),
                "field_size": len(values),
                "result_type_counts": _count_result_types(entries),
            }
        )

    if not sectional_results:
        return None

    sectional_results.sort(
        key=lambda item: (
            item["meet_num"] if item.get("meet_num") is not None else float("inf"),
            item.get("sectional_name") or "",
        )
    )

    all_values_sorted = sorted(all_result_values, reverse=not lower_is_better)
    raw_overall_place = _project_place(all_values_sorted, normalized_value, event_type, event_name)

    return {
        "event": event_name,
        "event_type": event_type,
        "gender": gender,
        "year": year,
        "meet_type": meet_type,
        "comparison_count": len(all_values_sorted),
        "projected_place": raw_overall_place,
        "projected_place_label": _format_place_label(raw_overall_place),
        "input_value": normalized_value,
        "sectional_results": sectional_results,
    }


def _normalize_performance_input(value, event_type: str) -> float:
    if value is None:
        raise ValueError("performance_value is required")

    if isinstance(value, (int, float)):
        return float(value)

    if not isinstance(value, str):
        raise TypeError("performance_value must be a string or number")

    cleaned = value.strip()
    if not cleaned:
        raise ValueError("performance_value cannot be empty")

    if _is_lower_better(event_type):
        return float(CONVERSION.time_to_seconds(cleaned))
    return float(CONVERSION.distance_to_inches(cleaned))


def _project_place(result_values, candidate_value, event_type: str, event_name: str) -> str:
    comparator = (lambda existing: existing < candidate_value) if _is_lower_better(event_type) else (
        lambda existing: existing > candidate_value
    )

    for index, existing in enumerate(result_values, start=1):
        if not comparator(existing):
            return str(index)

    if event_name in SPRINT_DNQ_EVENTS:
        return "DNQ for Finals"

    return str(len(result_values) + 1)


def _competition_rank_rows(rows: List[Dict[str, Any]], lower_is_better: bool, value_key: str = "result_value"):
    if not rows:
        return []

    default_value = float("inf") if lower_is_better else float("-inf")
    sorted_rows = sorted(
        rows,
        key=lambda item: item.get(value_key, default_value),
        reverse=not lower_is_better,
    )

    ranked = []
    last_value = object()
    current_rank = 0
    for index, row in enumerate(sorted_rows, start=1):
        value = row.get(value_key)
        if index == 1 or value != last_value:
            current_rank = index
            last_value = value
        ranked_row = dict(row)
        ranked_row["rank"] = current_rank
        ranked.append(ranked_row)
    return ranked


