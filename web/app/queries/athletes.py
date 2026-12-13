"""Athletes

The athlete dashboard: badges, playoff history and personal bests. Rankings
are athlete_rankings.py; relay rosters athlete_relays.py.
"""


from sqlalchemy.orm import joinedload

from .. import db
from ..models import (
    Athlete,
    AthleteResult,
    Event,
    Meet,
)

from common import scoring

from .shared import (
    _school_logo_url,
    _select_best_result_entry,
    _select_preferred_result,
)
from .event_ranking import _compute_rank_for_event

from .meets import (
    _compute_stage_badge,
    _format_stage_result,
    _serialize_history_stage,
)

from .athlete_rankings import _add_dashboard_history_ranks
from .athlete_relays import _fetch_relay_rows_for_athlete


def get_athletes(limit=100):
    return Athlete.query.limit(limit).all()

def get_athlete_by_id(aid):
    return Athlete.query.get(aid)

def get_athlete_dashboard_data(athlete_id: int):
    """Aggregate the data needed to power the athlete dashboard."""

    athlete = (
        Athlete.query.options(joinedload(Athlete.school))
        .filter_by(athlete_id=athlete_id)
        .one_or_none()
    )
    if not athlete:
        return None

    badges = _compute_badges(athlete_id)
    playoff_history = _build_playoff_history(athlete_id)
    _add_dashboard_history_ranks(playoff_history, athlete)
    personal_bests = get_athlete_personal_bests(athlete_id, athlete_obj=athlete)

    school_logo_url = _school_logo_url(athlete.school) if athlete.school else None

    return {
        "athlete": {
            "id": athlete.athlete_id,
            "first": athlete.first,
            "last": athlete.last,
            "full_name": f"{athlete.first} {athlete.last}".strip(),
            "school": athlete.school.school_name if athlete.school else None,
            "school_id": athlete.school.school_id if athlete.school else None,
            "gender": athlete.gender,
            "graduation_year": athlete.graduation_year,
            "logo_url": school_logo_url,
        },
        "badges": badges,
        "playoff_history": playoff_history,
        "personal_bests": personal_bests,
    }

def _compute_badges(athlete_id: int):
    stage_results = (
        db.session.query(AthleteResult, Meet)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Event, AthleteResult.event == Event.event)
        .filter(
            AthleteResult.athlete_id == athlete_id,
            Meet.meet_type.in_(("Sectional", "Regional", "State")),
            AthleteResult.result_type == "Final",
            Event.event_type != "Relay",
        )
        .all()
    )

    relay_rows = _fetch_relay_rows_for_athlete(
        athlete_id,
        meet_types={"Sectional", "Regional", "State"},
    )
    for relay_result, meet, _event in relay_rows:
        stage_results.append((relay_result, meet))

    sectional = [item for item in stage_results if item[1].meet_type == "Sectional"]
    regional = [item for item in stage_results if item[1].meet_type == "Regional"]
    state = [item for item in stage_results if item[1].meet_type == "State"]

    # A "placer" is a scoring place -- top 8 at Sectional and Regional, top 9
    # at State -- as on the school page and the athlete cards.
    return {
        "sectional": _compute_stage_badge("Sectional", sectional, placer_threshold=scoring.scoring_places("Sectional")),
        "regional": _compute_stage_badge("Regional", regional, placer_threshold=scoring.scoring_places("Regional")),
        "state": _compute_stage_badge("State", state, placer_threshold=scoring.scoring_places("State")),
    }

def _build_playoff_history(athlete_id: int):
    results = (
        db.session.query(AthleteResult, Meet)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Event, AthleteResult.event == Event.event)
        .filter(
            AthleteResult.athlete_id == athlete_id,
            Meet.meet_type.in_(("Sectional", "Regional", "State")),
            AthleteResult.result_type.in_(("Final", "Prelim")),
            Event.event_type != "Relay",
        )
        .all()
    )

    relay_rows = _fetch_relay_rows_for_athlete(
        athlete_id,
        meet_types={"Sectional", "Regional", "State"},
    )
    for relay_result, meet, _event in relay_rows:
        results.append((relay_result, meet))

    if not results:
        return []

    history = {}

    for res, meet in results:
        key = (meet.year, res.event)
        entry = history.setdefault(
            key,
            {
                "year": meet.year,
                "event": res.event,
                "Sectional": None,
                "Regional": None,
                "State": None,
            },
        )

        candidate = {
            "result": res.result,
            "place": res.place,
            "result_type": getattr(res, "result_type", "Final"),
            "formatted": _format_stage_result(res.result, res.place),
            "meet_id": getattr(res, "meet_id", None),
            "result_value": getattr(res, "result2", None),
            "grade": getattr(res, "grade", None),
            "event": res.event,
            "source": res.__class__.__name__,
        }
        entry[meet.meet_type] = _select_preferred_result(entry[meet.meet_type], candidate)

    history_rows = []
    for values in history.values():
        history_rows.append(
            {
                "year": values["year"],
                "event": values["event"],
                "sectional": _serialize_history_stage(values["Sectional"], "Sectional", values["event"]),
                "regional": _serialize_history_stage(values["Regional"], "Regional", values["event"]),
                "state": _serialize_history_stage(values["State"], "State", values["event"]),
            }
        )

    history_rows.sort(key=lambda row: (-row["year"], row["event"]))
    return history_rows

def get_athlete_personal_bests(athlete_id: int, min_year: int = 2022, athlete_obj=None):
    """Return personal-best results for each individual event the athlete has contested."""

    athlete = athlete_obj
    if athlete is None:
        athlete = (
            Athlete.query.options(joinedload(Athlete.school))
            .filter_by(athlete_id=athlete_id)
            .one_or_none()
        )

    if not athlete:
        return []

    results = (
        db.session.query(AthleteResult, Meet, Event)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Event, AthleteResult.event == Event.event)
        .filter(
            AthleteResult.athlete_id == athlete_id,
            #AthleteResult.result_type == "Final",
            AthleteResult.result2.isnot(None),
            Event.event_type != "Relay",
            Meet.year.isnot(None),
            Meet.year >= min_year,
        )
        .all()
    )

    grouped = {}
    for result, meet, event in results:
        bucket = grouped.setdefault(
            event.event,
            {
                "event_type": event.event_type,
                "items": [],
            },
        )
        bucket["items"].append((result, meet))

    relay_entries = _fetch_relay_rows_for_athlete(
        athlete_id,
        min_year=min_year,
    )

    for relay_result, meet, event in relay_entries:
        if meet.year is None or (min_year is not None and meet.year < min_year):
            continue
        bucket = grouped.setdefault(
            event.event,
            {
                "event_type": event.event_type,
                "items": [],
            },
        )
        bucket["items"].append((relay_result, meet))

    if not grouped:
        return []

    personal_bests = []
    for event_name, data in grouped.items():
        selection = _select_best_result_entry(data["items"], data["event_type"])
        if not selection:
            continue

        best_result, best_meet = selection
        school_rank = None
        state_rank = None

        if data["event_type"] != "Relay":
            if athlete.school_id is not None:
                school_rank = _compute_rank_for_event(
                    event_name,
                    data["event_type"],
                    athlete.athlete_id,
                    min_year,
                    school_id=athlete.school_id,
                    gender=athlete.gender,
                )

            state_rank = _compute_rank_for_event(
                event_name,
                data["event_type"],
                athlete.athlete_id,
                min_year,
                gender=athlete.gender,
                school_id=None,
            )

        personal_bests.append(
            {
                "event": event_name,
                "event_type": data["event_type"],
                "result": best_result.result,
                "result_value": best_result.result2,
                "meet_type": best_meet.meet_type,
                "year": best_meet.year,
                "meet_id": best_meet.meet_id,
                "result_type": getattr(best_result, "result_type", "Final"),
                "school_rank": school_rank,
                "state_rank": state_rank,
            }
        )

    personal_bests.sort(key=lambda entry: entry["event"])
    return personal_bests
