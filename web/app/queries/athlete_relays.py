"""Relay rosters: which relays an athlete ran on.

relay_result rows carry their roster as names ("athlete_names"), so an
athlete's relays are found by matching names within their school. Used by the
athlete dashboard, the result rankings and the athlete cards. Split out of
athletes.py so those modules share it without importing each other.
"""
from sqlalchemy import func

from .. import db
from ..models import Athlete, Event, Meet, RelayResult

from .search_scoring import _normalize_name_text
from .meets import _extract_relay_names


def _fetch_relay_rows_for_athlete(athlete_id, meet_types=None, min_year=None):
    if athlete_id is None:
        return []

    athlete = Athlete.query.filter_by(athlete_id=athlete_id).one_or_none()
    if not athlete:
        return []

    normalized_name = _normalize_name_text(f"{athlete.first or ''} {athlete.last or ''}")
    if not normalized_name:
        return []

    query = (
        db.session.query(RelayResult, Meet, Event)
        .join(Meet, RelayResult.meet_id == Meet.meet_id)
        .join(Event, RelayResult.event == Event.event)
    )

    if athlete.school_id is not None:
        query = query.filter(RelayResult.school_id == athlete.school_id)

    if athlete.gender:
        query = query.filter(Meet.gender == athlete.gender)

    if meet_types:
        query = query.filter(Meet.meet_type.in_(tuple(meet_types)))

    if min_year is not None:
        query = query.filter(Meet.year.isnot(None), Meet.year >= min_year)

    last_name = (athlete.last or "").strip().lower()
    if last_name:
        query = query.filter(func.lower(RelayResult.athlete_names).like(f"%{last_name}%"))

    matched_rows = []
    for relay_result, meet, event in query.all():
        names_blob = relay_result.athlete_names or ""
        if _relay_entry_includes_athlete(names_blob, normalized_name):
            matched_rows.append((relay_result, meet, event))

    return matched_rows

def _relay_entry_includes_athlete(names_blob: str, normalized_target: str) -> bool:
    if not names_blob or not normalized_target:
        return False

    target_tokens = normalized_target.split()
    if not target_tokens:
        return False

    for candidate in _extract_relay_names(names_blob):
        if not candidate:
            continue
        candidate_tokens = candidate.split()
        if all(token in candidate_tokens for token in target_tokens):
            return True
    return False
