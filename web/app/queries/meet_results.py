"""Meet results: the Meets index (one season's tournament) and one meet's page.

The index is laid out as the tournament runs: State, then each Regional with
the Sectionals that feed it. The feed is not stored anywhere, so it is read
from the results -- a Sectional feeds the Regional where most of its schools
competed next. Every season so far has 32 Sectionals, 8 Regionals and one
State, but nothing here assumes those counts; the meets come from the table.

Team scores use the same rules as the rest of the site (see
``common/scoring.py``): Sectional/Regional score the top 8
(10-8-6-5-4-3-2-1), State the top 9 (10-8-7-6-5-4-3-2-1), and ties split the
points of the places they cover. Here they are computed for a whole season in
one pass, because the index needs every meet's winner at once.
"""

from collections import Counter, defaultdict
import os
from functools import lru_cache
from typing import Any, Dict, List, Optional

from sqlalchemy import text as sqlalchemy_text

from .. import db
from common import advancement, scoring
from common.standards import get_state_standard_display, meets_state_standard
from common.const import CONST
from common.logo import THUMBNAIL_SUBDIR

from .formatting import _format_mark, _format_result_display, _ordinal
from .shared import (
    _get_event_types_map,
    _display_sectional_host,
    _is_valid_postseason_mark,
    _schools_with_logos,
)
from .meets import _available_meet_years
from ..jobs.precompute_rankings import _person_name


GENDER_SLUGS = {'boys': 'Boys', 'girls': 'Girls'}
TYPE_SLUGS = {'sectional': 'Sectional', 'regional': 'Regional', 'state': 'State'}
TYPE_ORDER = {'State': 0, 'Regional': 1, 'Sectional': 2}

# One fixed order, the same as the percentiles page. Short hurdles differ by
# gender; whichever exists for the meet is shown.
EVENT_ORDER = [
    '100 Meters', '200 Meters', '400 Meters', '800 Meters', '1600 Meters', '3200 Meters',
    '100 Hurdles', '110 Hurdles', '300 Hurdles',
    '4 x 100 Relay', '4 x 400 Relay', '4 x 800 Relay',
    'High Jump', 'Long Jump', 'Pole Vault', 'Shot Put', 'Discus',
]
EVENT_LABELS = {
    '100 Meters': '100m', '200 Meters': '200m', '400 Meters': '400m', '800 Meters': '800m',
    '1600 Meters': '1600m', '3200 Meters': '3200m', '100 Hurdles': '100m Hurdles',
    '110 Hurdles': '110m Hurdles', '300 Hurdles': '300m Hurdles', '4 x 100 Relay': '4x100 Relay',
    '4 x 400 Relay': '4x400 Relay', '4 x 800 Relay': '4x800 Relay',
}


def meet_title(meet_type: str, meet_num: Optional[int]) -> str:
    return 'State Meet' if meet_type == 'State' else f'{meet_type} {meet_num}'


def meet_slug(meet) -> Dict[str, Any]:
    """url_for arguments for a meet row: year, gender, meet_type, num."""
    return dict(year=meet['year'], gender=meet['gender'].lower(),
                meet_type=meet['meet_type'].lower(), num=meet['meet_num'])


def _logo(school_id) -> Optional[str]:
    """The school's logo for lists: its small thumbnail (common/logo.py,
    ~2.8KB) when one exists, else the full logo. The meet and tournament
    pages show 100+ logos at 16-56px, so the full 300px files (~10KB each)
    were most of the page weight."""
    if school_id not in _schools_with_logos():
        return None
    name = f"{school_id}.{CONST.SCHOOL_LOGO_EXT}"
    if name in _thumbnails_on_disk():
        return f"/static/{CONST.SCHOOL_LOGO_STATIC_SUBDIR}/{THUMBNAIL_SUBDIR}/{name}"
    return f"/static/{CONST.SCHOOL_LOGO_STATIC_SUBDIR}/{name}"


_THUMB_DIR = os.path.join(CONST.WEB_DIR, "app", "static", CONST.SCHOOL_LOGO_STATIC_SUBDIR, THUMBNAIL_SUBDIR)


@lru_cache(maxsize=1)
def _thumbnails_on_disk() -> frozenset:
    """Thumbnail file names, read once (cleared with the other query caches)."""
    return frozenset(os.listdir(_THUMB_DIR)) if os.path.isdir(_THUMB_DIR) else frozenset()


def _rows(sql, **params):
    return [dict(r._mapping) for r in db.session.execute(sqlalchemy_text(sql), params)]


def _season_meets(year: int, gender: str) -> List[Dict[str, Any]]:
    meets = _rows("select meet_id, host, meet_type, meet_num, gender, year from meet "
                  "where year = :year and gender = :gender", year=year, gender=gender)
    for m in meets:
        m['host'] = (_display_sectional_host(m['host'], m['meet_num'], year, gender)
                     if m['meet_type'] == 'Sectional' else (m['host'] or '').strip())
        if m['host'].upper().startswith('IHSAA'):
            m['host'] = ''   # "IHSAA Boys State Championships" names the meet, not a host
        m['title'] = meet_title(m['meet_type'], m['meet_num'])
    return sorted(meets, key=lambda m: (TYPE_ORDER.get(m['meet_type'], 9), m['meet_num'] or 0))


def _placements(meet_ids):
    """(meet_id, school_id, event, place) for every scoring-range finish."""
    if not meet_ids:
        return []
    ids = ','.join(str(int(i)) for i in meet_ids)
    individual = _rows(
        f"select ar.meet_id, a.school_id, ar.event, ar.place from athlete_result ar "
        f"join athlete a on a.athlete_id = ar.athlete_id "
        f"where ar.meet_id in ({ids}) and ar.result_type = 'Final' and ar.place between 1 and 9")
    relays = _rows(
        f"select meet_id, school_id, event, place from relay_result "
        f"where meet_id in ({ids}) and place between 1 and 9")
    return individual + relays


def _participants(meet_ids):
    """{meet_id: {school_id, ...}} -- every school with an entry."""
    out = defaultdict(set)
    if not meet_ids:
        return out
    ids = ','.join(str(int(i)) for i in meet_ids)
    for r in _rows(f"select distinct ar.meet_id, a.school_id from athlete_result ar "
                   f"join athlete a on a.athlete_id = ar.athlete_id where ar.meet_id in ({ids}) "
                   f"union select distinct meet_id, school_id from relay_result where meet_id in ({ids})"):
        out[r['meet_id']].add(r['school_id'])
    return out


def _team_scores(meets, participants, names) -> Dict[int, List[Dict[str, Any]]]:
    """{meet_id: [{school_id, name, points, rank, logo}, ...]} best first.

    Ties in the team standings share a rank (two teams on 52 are both 3rd)."""
    # The one scoring rule (common/scoring.py), as the school page uses it:
    # points per event from the recorded places (ties split the places they
    # cover), totals ranked with equal totals sharing a place.
    types = {m['meet_id']: m['meet_type'] for m in meets}
    by_event = defaultdict(list)   # (meet, event) -> [(school, place)]
    for p in _placements(list(types)):
        by_event[(p['meet_id'], p['event'])].append((p['school_id'], p['place']))

    points = defaultdict(lambda: defaultdict(float))
    for (meet_id, _event), placements in by_event.items():
        for school_id, value in scoring.points_by_place(scoring.points_table(types[meet_id]), placements).items():
            points[meet_id][school_id] += value

    out = {}
    for m in meets:
        meet_id = m['meet_id']
        totals = {s: points[meet_id].get(s, 0) for s in participants.get(meet_id, ())}
        ranks = scoring.competition_ranks(totals)
        teams = sorted(totals, key=lambda s: (ranks[s], names.get(s, '')))
        ranked = [dict(school_id=school_id, name=names.get(school_id, ''),
                       points=round(totals[school_id], 1), rank=ranks[school_id],
                       tied=False, logo=_logo(school_id))
                  for school_id in teams]
        counts = Counter(t['rank'] for t in ranked)
        for t in ranked:
            t['tied'] = counts[t['rank']] > 1
        out[meet_id] = ranked
    return out


def _school_names(school_ids):
    if not school_ids:
        return {}
    ids = ','.join(str(int(i)) for i in school_ids)
    return {r['school_id']: r['school_name'] for r in
            _rows(f"select school_id, school_name from school where school_id in ({ids})")}


def _feeds(meets, participants) -> Dict[int, Optional[int]]:
    """{meet_id: meet_id of the next round} -- the next-round meet that most of
    this meet's schools also entered. State has no next round."""
    next_type = {'Sectional': 'Regional', 'Regional': 'State'}
    out = {}
    for m in meets:
        nxt = next_type.get(m['meet_type'])
        candidates = [c for c in meets if c['meet_type'] == nxt]
        mine = participants.get(m['meet_id'], set())
        best = max(candidates, key=lambda c: (len(mine & participants.get(c['meet_id'], set())),
                                              -(c['meet_num'] or 0)), default=None)
        out[m['meet_id']] = best['meet_id'] if best and mine & participants.get(best['meet_id'], set()) else None
    return out


# Cached: the Meets index and every meet page of a season need the whole
# season's team scores, which were recomputed on each request. Read-only for
# callers; cleared with the other query caches when Track.db changes.
@lru_cache(maxsize=16)
def _season(year: int, gender: str):
    meets = _season_meets(year, gender)
    participants = _participants([m['meet_id'] for m in meets])
    names = _school_names({s for ss in participants.values() for s in ss})
    scores = _team_scores(meets, participants, names)
    feeds = _feeds(meets, participants)
    return meets, participants, names, scores, feeds


def meet_seasons() -> List[int]:
    return sorted(_available_meet_years(), reverse=True)


def meets_index(year: int, gender: str) -> Dict[str, Any]:
    """The season's tournament: State, then each Regional with its Sectionals."""
    meets, participants, names, scores, feeds = _season(year, gender)

    def card(m):
        teams = scores.get(m['meet_id'], [])
        winners = [t for t in teams if t['rank'] == 1 and t['points'] > 0]
        # Each school's team place and points here, by name (the tournament
        # page's playoff path shows how a school did at each meet).
        standings = {t['name']: [t['rank'], t['points']] for t in teams}
        return dict(m, slug=meet_slug(m), winners=winners, top=teams[:5], team_count=len(teams),
                    has_results=bool(teams), standings=standings,
                    schools=sorted(names.get(s, '') for s in participants.get(m['meet_id'], ())))

    state = next((card(m) for m in meets if m['meet_type'] == 'State'), None)
    regionals = []
    for r in (m for m in meets if m['meet_type'] == 'Regional'):
        sectionals = [card(s) for s in meets if s['meet_type'] == 'Sectional' and feeds.get(s['meet_id']) == r['meet_id']]
        regionals.append(dict(card(r), sectionals=sectionals))
    placed = {s['meet_id'] for r in regionals for s in r['sectionals']}
    unplaced = [card(s) for s in meets if s['meet_type'] == 'Sectional' and s['meet_id'] not in placed]
    # Each entered school's logo, by name (the tournament page's school
    # filter shows the chosen school's logo in its chip).
    logos = {name: _logo(sid) for sid, name in names.items() if name and _logo(sid)}
    return dict(year=year, gender=gender, state=state, regionals=regionals, unplaced=unplaced, logos=logos,
                has_results=any(scores.get(m['meet_id']) for m in meets))


def meet_detail(year: int, gender: str, meet_type: str, num: int) -> Optional[Dict[str, Any]]:
    meets, participants, names, scores, feeds = _season(year, gender)
    meet = next((m for m in meets if m['meet_type'] == meet_type
                 and (meet_type == 'State' or m['meet_num'] == num)), None)
    if not meet:
        return None
    meet_id = meet['meet_id']
    by_id = {m['meet_id']: m for m in meets}

    # ---- Round links ----
    nxt = by_id.get(feeds.get(meet_id))
    feeders = [m for m in meets if feeds.get(m['meet_id']) == meet_id]
    siblings = [m for m in meets if m['meet_type'] == meet_type]

    # ---- Event results ----
    event_types = _get_event_types_map()   # cached: one query per database
    individual = _rows(
        "select ar.athlete_id, a.first, a.last, ar.grade, a.school_id, s.school_name, ar.event, "
        "ar.result_type, ar.result, ar.result2, ar.place from athlete_result ar "
        "join athlete a on a.athlete_id = ar.athlete_id join school s on s.school_id = a.school_id "
        "where ar.meet_id = :m", m=meet_id)
    relays = _rows(
        "select r.school_id, s.school_name, r.event, r.result, r.result2, r.place "
        "from relay_result r join school s on s.school_id = r.school_id where r.meet_id = :m", m=meet_id)
    table = scoring.points_table(meet_type)

    def mark(row, event):
        etype = event_types.get(event, 'Track')
        field = etype == CONST.EVENT_TYPE.FIELD
        valid = _is_valid_postseason_mark(row['result2'], CONST.EVENT_TYPE.FIELD if field else 'Track')
        # A hand time keeps its "h" (_format_mark).
        return (_format_mark(row['result2'], 'Field' if field else 'Track', row['result']) if valid
                else (row['result'] or '—')), valid, field

    def stan(row, event, valid):
        # Meets the state automatic-qualifying standard ("STAN"): a valid,
        # fully automatic mark at or beyond the event's standard for that year.
        # A hand time never earns the standard (common/advancement.py).
        if not valid or not advancement.is_fat(row['result']):
            return False
        return meets_state_standard(row['result2'], gender, event, event_types.get(event, 'Track'), year=year)

    def order_key(row, valid, field):
        place = row['place'] if row['place'] and row['place'] > 0 else 999
        value = row['result2'] if valid else None
        return (place, 0 if valid else 1, (-value if field else value) if value is not None else 0)

    events = defaultdict(lambda: dict(final=[], prelim=[]))
    finals_by_event = defaultdict(set)
    for r in individual:
        if r['result_type'] == 'Final':
            finals_by_event[r['event']].add(r['athlete_id'])
    for r in individual:
        text, valid, field = mark(r, r['event'])
        is_final = r['result_type'] == 'Final'
        if not is_final and r['athlete_id'] in finals_by_event[r['event']]:
            continue   # made the final: the final row tells it
        entry = dict(place=r['place'] if r['place'] and r['place'] > 0 else None,
                     name=_person_name(f"{(r['first'] or '').strip()} {(r['last'] or '').strip()}".strip()),
                     athlete_id=r['athlete_id'], grade=r['grade'], school_id=r['school_id'],
                     school=r['school_name'], logo=_logo(r['school_id']), mark=text, valid=valid,
                     stan=stan(r, r['event'], valid), _key=order_key(r, valid, field))
        events[r['event']]['final' if is_final else 'prelim'].append(entry)
    for r in relays:
        text, valid, field = mark(r, r['event'])
        events[r['event']]['final'].append(dict(
            place=r['place'] if r['place'] and r['place'] > 0 else None, name=r['school_name'],
            school_id=r['school_id'], school=r['school_name'], logo=_logo(r['school_id']), mark=text, valid=valid,
            stan=stan(r, r['event'], valid),
            relay=True,   # runners left out: not every relay has them recorded
            _key=order_key(r, valid, field)))

    ordered = []
    for event in EVENT_ORDER:
        if event not in events:
            continue
        groups = events[event]
        for key in ('final', 'prelim'):
            groups[key].sort(key=lambda e: e['_key'])
            for e in groups[key]:
                e.pop('_key', None)
                e['scoring'] = key == 'final' and e['place'] in table
                e['place_label'] = _ordinal(e['place']) if e['place'] else '—'
        # Team points each finalist earned: the one scoring rule
        # (common/scoring.py), ties splitting the places they share -- so an
        # event's points add up to what it gave the team scores.
        earned = scoring.points_by_place(table, [(i, e['place']) for i, e in enumerate(groups['final']) if e['place']])
        for i, e in enumerate(groups['final']):
            e['points'] = earned.get(i) or None
        ordered.append(dict(name=event, label=EVENT_LABELS.get(event, event),
                            relay='Relay' in event, field=event_types.get(event) == 'Field',
                            final=groups['final'], prelim=groups['prelim'],
                            standard=get_state_standard_display(gender, event, year)))

    return dict(
        meet=dict(meet, slug=meet_slug(meet)),
        year=year, gender=gender,
        teams=scores.get(meet_id, []),
        scoring_places=max(table),
        events=ordered,
        next_round=dict(nxt, slug=meet_slug(nxt)) if nxt else None,
        feeders=[dict(m, slug=meet_slug(m)) for m in feeders],
        siblings=[dict(m, slug=meet_slug(m)) for m in siblings],
    )
