"""Athlete rankings: where a mark stands among everyone else's.

A result's statewide, like-school and same-grade ranks (the result detail
page), a hypothetical mark's ranks, and the ranks beside each row of the
athlete dashboard's playoff history. Rankings use each athlete's best mark
from any round and leave out NT/DNF/DQ. Split out of athletes.py.
"""
from bisect import bisect_left
from functools import lru_cache
from math import isfinite
from typing import Optional

from sqlalchemy import and_, func
from sqlalchemy.orm import joinedload

from .. import db
from ..models import Athlete, AthleteResult, Event, Meet, RelayResult, School, SchoolEnrollment

from common.const import CONST

from .shared import (
    _is_better,
    _is_lower_better,
    _is_valid_postseason_mark,
)
from .event_ranking import (
    _compute_cohort_ranking,
    _normalize_performance_input,
    estimate_event_rank,
)

from .meets import _estimate_relay_rank


def _grade_key(grade):
    value = str(grade or "").strip().upper()
    return {"9": "FR", "10": "SO", "11": "JR", "12": "SR"}.get(value, value)


@lru_cache(maxsize=512)
def _stage_cohort(year, event, meet_type, gender, is_relay):
    """Everyone's mark in one statewide event/season/round, ready to rank.

    Individuals contribute their best valid mark from any round at each meet
    (a prelim is a mark they ran), as every ranking on the site does; relays
    one mark per school per meet. NT/DNF/DQ marks are left out.

    Returns {"lower": bool, "marks": {(entrant, meet): (value, grade)},
    "values": sorted marks, "grades": {grade: sorted marks}}, marks signed so
    smaller is always better. Cached: the cohort is the same for every athlete
    in it, and building it reads every result in the event. Cleared with the
    other query caches when Track.db changes.
    """
    if is_relay:
        rows = (
            db.session.query(RelayResult.school_id, RelayResult.meet_id, RelayResult.result,
                             RelayResult.result2)
            .join(Meet, RelayResult.meet_id == Meet.meet_id)
            .filter(RelayResult.event == event, Meet.year == year,
                    Meet.meet_type == meet_type, Meet.gender == gender)
            .all()
        )
        event_type = CONST.EVENT_TYPE.TRACK
        entries = {(row[0], row[1]): (row[2], row[3], None) for row in rows}
    else:
        event_type = (db.session.query(Event.event_type).filter(Event.event == event).scalar()
                      or CONST.EVENT_TYPE.TRACK)
        rows = (
            db.session.query(AthleteResult.athlete_id, AthleteResult.meet_id, AthleteResult.result,
                             AthleteResult.result2, AthleteResult.grade)
            .join(Meet, AthleteResult.meet_id == Meet.meet_id)
            .filter(AthleteResult.event == event,
                    AthleteResult.result_type.in_(("Final", "Prelim")),
                    Meet.year == year, Meet.meet_type == meet_type, Meet.gender == gender)
            .all()
        )
        lower = _is_lower_better(event_type)
        entries = {}
        for athlete_id, meet_id, result, value, grade in rows:
            if not _is_valid_postseason_mark(value, event_type):
                continue
            key = (athlete_id, meet_id)
            existing = entries.get(key)
            if existing is None or _is_better(value, existing[1], lower):
                entries[key] = (result, value, grade)

    lower = _is_lower_better(event_type)
    direction = 1 if lower else -1
    marks = {}
    grades = {}
    for key, (result, value, grade) in entries.items():
        if (value is None or not isfinite(value) or not 0 < value < 9999
                or str(result or "").strip().isalpha()):
            continue
        signed = direction * value
        grade = _grade_key(grade)
        marks[key] = (signed, grade)
        if grade:
            grades.setdefault(grade, []).append(signed)
    return {
        "marks": marks,
        "values": sorted(signed for signed, _grade in marks.values()),
        "grades": {grade: sorted(values) for grade, values in grades.items()},
    }


def _add_dashboard_history_ranks(history, athlete):
    """Rank dashboard rows across statewide event/year/stage/gender cohorts
    (see _stage_cohort). Class means the grade recorded for that race. Relay
    teams receive a statewide rank but have no single class to compare."""
    for row in history or ():
        for key in ("sectional", "regional", "state"):
            stage = row.get(key)
            if not stage:
                continue
            stage["state_rank"] = None
            stage["class_rank"] = None
            is_relay = bool(stage.get("is_relay"))
            cohort = _stage_cohort(row["year"], row["event"], stage["meet_type"], athlete.gender, is_relay)
            target_id = athlete.school_id if is_relay else athlete.athlete_id
            target = cohort["marks"].get((target_id, stage["meet_id"]))
            if target is None:
                continue
            value, grade = target
            stage["state_rank"] = {
                "rank": bisect_left(cohort["values"], value) + 1,
                "total": len(cohort["values"]),
            }
            if grade and not is_relay and grade in cohort["grades"]:
                values = cohort["grades"][grade]
                stage["class_rank"] = {
                    "rank": bisect_left(values, value) + 1,
                    "total": len(values), "grade": grade,
                }


def get_athlete_result_rankings(athlete_id: int, meet_id: int, event_name: str, result_type: str = "Final"):
    """Return ranking breakdown for a specific athlete result across multiple cohorts."""

    base_row = (
        db.session.query(AthleteResult, Athlete, Meet, Event, School)
        .join(Athlete, AthleteResult.athlete_id == Athlete.athlete_id)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .join(Event, AthleteResult.event == Event.event)
        .outerjoin(School, Athlete.school_id == School.school_id)
        .filter(
            AthleteResult.athlete_id == athlete_id,
            AthleteResult.meet_id == meet_id,
            AthleteResult.event == event_name,
            AthleteResult.result_type == result_type,
        )
        .one_or_none()
    )

    if not base_row:
        event_model = Event.query.filter_by(event=event_name).one_or_none()
        if event_model and event_model.event_type == "Relay":
            return _get_relay_result_rankings(athlete_id, meet_id, event_name, result_type)
        return None

    athlete_result, athlete, meet, event, school = base_row

    if athlete_result.result2 is None or meet.year is None or not meet.meet_type or not meet.gender:
        return None
    # An NT/DNF/DQ has no place in a ranking.
    if not _is_valid_postseason_mark(athlete_result.result2, event.event_type):
        return None

    year = meet.year
    gender = meet.gender
    meet_type = meet.meet_type
    event_type = event.event_type
    result_grade = athlete_result.grade
    year_key = year

    enrollment_value = None
    if athlete.school_id is not None and year_key is not None:
        enrollment_record = (
            SchoolEnrollment.query.filter_by(
                school_id=athlete.school_id,
                year=year_key,
            ).one_or_none()
        )
        if enrollment_record:
            enrollment_value = enrollment_record.enrollment

    rows = (
        db.session.query(
            AthleteResult.athlete_id.label("athlete_id"),
            AthleteResult.meet_id.label("meet_id"),
            AthleteResult.result_type.label("result_type"),
            AthleteResult.result.label("result"),
            AthleteResult.result2.label("result_value"),
            AthleteResult.grade.label("grade"),
            AthleteResult.place.label("place"),
            Athlete.first.label("first"),
            Athlete.last.label("last"),
            Athlete.school_id.label("school_id"),
            School.school_name.label("school_name"),
            SchoolEnrollment.enrollment.label("enrollment"),
            Meet.host.label("meet_host"),
            Meet.meet_num.label("meet_num"),
        )
        .join(Athlete, AthleteResult.athlete_id == Athlete.athlete_id)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .outerjoin(School, Athlete.school_id == School.school_id)
        .outerjoin(
            SchoolEnrollment,
            and_(
                SchoolEnrollment.school_id == Athlete.school_id,
                SchoolEnrollment.year == year_key,
            ),
        )
        .filter(
            AthleteResult.event == event_name,
            AthleteResult.result_type.in_(("Final", "Prelim")),
            AthleteResult.result2.isnot(None),
            Meet.year == year,
            Meet.meet_type == meet_type,
            Meet.gender == gender,
        )
        .all()
    )

    # Rankings use each athlete's best mark from any round at the meet (a
    # prelim is a mark they ran); NT/DNF/DQ marks are left out. The result
    # being viewed is ranked by its own mark.
    lower_is_better = _is_lower_better(event_type)
    resolved_rows = {}
    for row in rows:
        if not _is_valid_postseason_mark(row.result_value, event_type):
            continue
        key = (row.athlete_id, row.meet_id)
        if key == (athlete_id, meet_id):
            if row.result_type == result_type:
                resolved_rows[key] = row
            continue
        existing = resolved_rows.get(key)
        if existing is None or _is_better(row.result_value, existing.result_value, lower_is_better):
            resolved_rows[key] = row

    entries = []
    for row in resolved_rows.values():
        if row.result_value is None:
            continue
        full_name = " ".join(filter(None, [row.first, row.last])).strip()
        entries.append(
            {
                "athlete_id": row.athlete_id,
                "meet_id": row.meet_id,
                "result": row.result,
                "result_value": row.result_value,
                "grade": row.grade,
                "place": row.place,
                "full_name": full_name,
                "school_id": row.school_id,
                "school_name": row.school_name,
                "enrollment": row.enrollment,
                "meet_host": row.meet_host,
                "meet_num": row.meet_num,
            }
        )

    if not entries:
        return None

    target_key = {"athlete_id": athlete_id, "meet_id": meet_id}

    overall_info = _compute_cohort_ranking(entries, target_key, lower_is_better)

    like_info = None
    if enrollment_value is not None:
        lower_bound = int(round(enrollment_value * 0.75))
        upper_bound = int(round(enrollment_value * 1.25))

        like_info = _compute_cohort_ranking(
            entries,
            target_key,
            lower_is_better,
            filter_fn=lambda item: item["enrollment"] is not None
            and lower_bound <= item["enrollment"] <= upper_bound,
        )

        if like_info:
            like_info["criteria"] = {
                "enrollment": enrollment_value,
                "min_enrollment": lower_bound,
                "max_enrollment": upper_bound,
            }

    grade_info = None
    if result_grade:
        grade_info = _compute_cohort_ranking(
            entries,
            target_key,
            lower_is_better,
            filter_fn=lambda item: item["grade"] == result_grade,
        )
        if grade_info:
            grade_info["criteria"] = {"grade": result_grade}

    where_do_i_rank = None
    performance_input = athlete_result.result or athlete_result.result2
    if performance_input:
        try:
            where_do_i_rank = estimate_event_rank(
                event_name=event_name,
                performance_value=performance_input,
                gender=gender,
                year=year,
                meet_type=meet_type,
            )
        except Exception:  # pragma: no-cover - defensive guard
            where_do_i_rank = None

    return {
        "context": {
            "year": year,
            "gender": gender,
            "event": event_name,
            "meet_type": meet_type,
            "result_type": result_type,
            "event_type": event_type,
        },
        "target_result": {
            "athlete_id": athlete.athlete_id,
            "athlete_name": " ".join(filter(None, [athlete.first, athlete.last])).strip(),
            "result": athlete_result.result,
            "result_value": athlete_result.result2,
            "grade": athlete_result.grade,
            "school_id": athlete.school_id,
            "school_name": school.school_name if school else None,
            "enrollment": enrollment_value,
            "place": athlete_result.place,
            "meet_id": meet.meet_id,
            "meet_host": meet.host,
            "meet_num": meet.meet_num,
            "year": year,
        },
        "rankings": {
            "overall": overall_info,
            "like_schools": like_info,
            "same_grade": grade_info,
        },
        "where_do_i_rank": where_do_i_rank,
    }

def _get_relay_result_rankings(athlete_id: int, meet_id: int, event_name: str, result_type: Optional[str]):
    athlete = (
        Athlete.query.options(joinedload(Athlete.school))
        .filter_by(athlete_id=athlete_id)
        .one_or_none()
    )
    if not athlete or athlete.school_id is None:
        return None

    relay_payload = (
        db.session.query(RelayResult, Meet, School, Event)
        .join(Meet, RelayResult.meet_id == Meet.meet_id)
        .outerjoin(School, RelayResult.school_id == School.school_id)
        .join(Event, RelayResult.event == Event.event)
        .filter(
            RelayResult.school_id == athlete.school_id,
            RelayResult.meet_id == meet_id,
            RelayResult.event == event_name,
        )
        .one_or_none()
    )
    if not relay_payload:
        return None

    relay_result, meet, school, event_model = relay_payload

    if relay_result.result2 is None or meet.year is None or not meet.meet_type or not meet.gender:
        return None

    year = meet.year
    gender = meet.gender
    meet_type = meet.meet_type
    event_type = event_model.event_type or "Relay"
    school_obj = school or athlete.school

    enrollment_value = None
    if year is not None:
        enrollment_record = (
            SchoolEnrollment.query.filter_by(
                school_id=athlete.school_id,
                year=year,
            ).one_or_none()
        )
        if enrollment_record:
            enrollment_value = enrollment_record.enrollment

    rows = (
        db.session.query(
            RelayResult.school_id.label("team_id"),
            RelayResult.meet_id.label("meet_id"),
            RelayResult.result.label("result"),
            RelayResult.result2.label("result_value"),
            RelayResult.place.label("place"),
            RelayResult.athlete_names.label("athlete_names"),
            School.school_name.label("school_name"),
            SchoolEnrollment.enrollment.label("enrollment"),
            Meet.host.label("meet_host"),
            Meet.meet_num.label("meet_num"),
        )
        .join(Meet, RelayResult.meet_id == Meet.meet_id)
        .outerjoin(School, RelayResult.school_id == School.school_id)
        .outerjoin(
            SchoolEnrollment,
            and_(
                SchoolEnrollment.school_id == RelayResult.school_id,
                SchoolEnrollment.year == year,
            ),
        )
        .filter(
            RelayResult.event == event_name,
            Meet.year == year,
            Meet.meet_type == meet_type,
            Meet.gender == gender,
            RelayResult.result2.isnot(None),
        )
        .all()
    )

    entries = []
    for row in rows:
        if row.result_value is None:
            continue
        display_name = row.athlete_names or row.school_name or "Relay Team"
        entries.append(
            {
                "athlete_id": row.team_id,
                "meet_id": row.meet_id,
                "result": row.result,
                "result_value": row.result_value,
                "grade": None,
                "place": row.place,
                "full_name": display_name,
                "school_id": row.team_id,
                "school_name": row.school_name,
                "enrollment": row.enrollment,
                "meet_host": row.meet_host,
                "meet_num": row.meet_num,
            }
        )

    if not entries:
        return None

    target_key = {"athlete_id": athlete.school_id, "meet_id": meet_id}
    lower_is_better = _is_lower_better(event_type)

    overall_info = _compute_cohort_ranking(entries, target_key, lower_is_better)
    if not overall_info:
        return None

    like_info = None
    if enrollment_value is not None:
        lower_bound = int(round(enrollment_value * 0.75))
        upper_bound = int(round(enrollment_value * 1.25))
        like_info = _compute_cohort_ranking(
            entries,
            target_key,
            lower_is_better,
            filter_fn=lambda item: item["enrollment"] is not None
            and lower_bound <= item["enrollment"] <= upper_bound,
        )

        if like_info:
            like_info["criteria"] = {
                "enrollment": enrollment_value,
                "min_enrollment": lower_bound,
                "max_enrollment": upper_bound,
            }

    performance_input = relay_result.result2 if relay_result.result2 is not None else relay_result.result
    where_do_i_rank = None
    if performance_input is not None:
        try:
            where_do_i_rank = _estimate_relay_rank(
                event_name=event_name,
                performance_value=performance_input,
                gender=gender,
                year=year,
                meet_type=meet_type,
                event_type=event_type,
            )
        except Exception:
            where_do_i_rank = None

    return {
        "context": {
            "year": year,
            "gender": gender,
            "event": event_name,
            "meet_type": meet_type,
            "result_type": result_type or "Final",
            "event_type": event_type or "Relay",
        },
        "target_result": {
            "athlete_id": athlete.athlete_id,
            "athlete_name": relay_result.athlete_names
            or (school_obj.school_name if school_obj else None),
            "result": relay_result.result,
            "result_value": relay_result.result2,
            "grade": None,
            "school_id": athlete.school_id,
            "school_name": school_obj.school_name if school_obj else None,
            "enrollment": enrollment_value,
            "place": relay_result.place,
            "meet_id": meet.meet_id,
            "meet_host": meet.host,
            "meet_num": meet.meet_num,
            "year": year,
            "relay_team": relay_result.athlete_names,
        },
        "rankings": {
            "overall": overall_info,
            "like_schools": like_info,
            "same_grade": None,
        },
        "where_do_i_rank": where_do_i_rank,
    }

def get_hypothetical_result_rankings(
    event_name: str,
    performance_input: str,
    gender: str,
    year: int,
    meet_type: str = "Sectional",
    enrollment: Optional[int] = None,
    grade_level: Optional[str] = None,
):
    """Build ranking data for a hypothetical performance, similar to get_athlete_result_rankings."""

    event = Event.query.filter_by(event=event_name).one_or_none()
    if not event or not event.event_type:
        return None

    event_type = event.event_type

    # A pure-alpha token (e.g. "DNF", "NT") isn't a real performance to rank
    # against -- Conversion maps these to a sentinel value (9999s / 0in)
    # rather than raising, so reject them here explicitly instead of
    # nonsensically ranking the user's hypothetical entry against "9999
    # seconds" or "0 inches".
    if isinstance(performance_input, str) and performance_input.strip().isalpha():
        return None

    try:
        normalized_value = _normalize_performance_input(performance_input, event_type)
    except (ValueError, TypeError):
        return None

    lower_is_better = _is_lower_better(event_type)
    gender_filter = func.lower(Meet.gender) == (gender or "").strip().lower()

    # Format the display string for the input performance
    display_result = str(performance_input).strip()

    # Fetch all results for this event/year/meet_type/gender
    rows = (
        db.session.query(
            AthleteResult.athlete_id.label("athlete_id"),
            AthleteResult.meet_id.label("meet_id"),
            AthleteResult.result.label("result"),
            AthleteResult.result2.label("result_value"),
            AthleteResult.grade.label("grade"),
            AthleteResult.place.label("place"),
            Athlete.first.label("first"),
            Athlete.last.label("last"),
            Athlete.school_id.label("school_id"),
            School.school_name.label("school_name"),
            SchoolEnrollment.enrollment.label("enrollment"),
            Meet.host.label("meet_host"),
            Meet.meet_num.label("meet_num"),
        )
        .join(Athlete, AthleteResult.athlete_id == Athlete.athlete_id)
        .join(Meet, AthleteResult.meet_id == Meet.meet_id)
        .outerjoin(School, Athlete.school_id == School.school_id)
        .outerjoin(
            SchoolEnrollment,
            and_(
                SchoolEnrollment.school_id == Athlete.school_id,
                SchoolEnrollment.year == year,
            ),
        )
        .filter(
            AthleteResult.event == event_name,
            AthleteResult.result2.isnot(None),
            Meet.year == year,
            Meet.meet_type == meet_type,
            gender_filter,
        )
        .all()
    )

    # Build entries list including the hypothetical athlete
    HYPOTHETICAL_ID = -1
    HYPOTHETICAL_MEET_ID = -1

    entries = [
        {
            "athlete_id": HYPOTHETICAL_ID,
            "meet_id": HYPOTHETICAL_MEET_ID,
            "result": display_result,
            "result_value": normalized_value,
            "grade": grade_level,
            "place": None,
            "full_name": "Your Athlete",
            "school_id": None,
            "school_name": None,
            "enrollment": enrollment,
            "meet_host": None,
            "meet_num": None,
        }
    ]

    for row in rows:
        if row.result_value is None:
            continue
        full_name = " ".join(filter(None, [row.first, row.last])).strip()
        entries.append(
            {
                "athlete_id": row.athlete_id,
                "meet_id": row.meet_id,
                "result": row.result,
                "result_value": row.result_value,
                "grade": row.grade,
                "place": row.place,
                "full_name": full_name,
                "school_id": row.school_id,
                "school_name": row.school_name,
                "enrollment": row.enrollment,
                "meet_host": row.meet_host,
                "meet_num": row.meet_num,
            }
        )

    if len(entries) < 2:
        return None

    target_key = {"athlete_id": HYPOTHETICAL_ID, "meet_id": HYPOTHETICAL_MEET_ID}

    overall_info = _compute_cohort_ranking(entries, target_key, lower_is_better)

    like_info = None
    if enrollment is not None:
        lower_bound = int(round(enrollment * 0.75))
        upper_bound = int(round(enrollment * 1.25))

        like_info = _compute_cohort_ranking(
            entries,
            target_key,
            lower_is_better,
            filter_fn=lambda item: item["enrollment"] is not None
            and lower_bound <= item["enrollment"] <= upper_bound,
        )
        if like_info:
            like_info["criteria"] = {
                "enrollment": enrollment,
                "min_enrollment": lower_bound,
                "max_enrollment": upper_bound,
            }

    grade_info = None
    if grade_level:
        grade_info = _compute_cohort_ranking(
            entries,
            target_key,
            lower_is_better,
            filter_fn=lambda item: item["grade"] == grade_level,
        )
        if grade_info:
            grade_info["criteria"] = {"grade": grade_level}

    # Sectional projections
    where_do_i_rank = None
    try:
        where_do_i_rank = estimate_event_rank(
            event_name=event_name,
            performance_value=performance_input,
            gender=gender,
            year=year,
            meet_type=meet_type,
        )
    except Exception:
        where_do_i_rank = None

    return {
        "context": {
            "year": year,
            "gender": gender,
            "event": event_name,
            "meet_type": meet_type,
            "result_type": "Final",
            "event_type": event_type,
        },
        "target_result": {
            "athlete_id": HYPOTHETICAL_ID,
            "athlete_name": "Your Athlete",
            "result": display_result,
            "result_value": normalized_value,
            "grade": grade_level,
            "school_id": None,
            "school_name": None,
            "enrollment": enrollment,
            "place": None,
            "meet_id": HYPOTHETICAL_MEET_ID,
            "meet_host": None,
            "meet_num": None,
            "year": year,
        },
        "rankings": {
            "overall": overall_info,
            "like_schools": like_info,
            "same_grade": grade_info,
        },
        "where_do_i_rank": where_do_i_rank,
    }
