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

# One fixed order: running events, hurdles, relays, then the jumps (high
# jump, pole vault, long jump) and throws -- the order the user chose for the
# Results page's event line. Short hurdles differ by gender; whichever exists
# for the meet is shown.
EVENT_ORDER = [
    '100 Meters', '200 Meters', '400 Meters', '800 Meters', '1600 Meters', '3200 Meters',
    '100 Hurdles', '110 Hurdles', '300 Hurdles',
    '4 x 100 Relay', '4 x 400 Relay', '4 x 800 Relay',
    'High Jump', 'Pole Vault', 'Long Jump', 'Shot Put', 'Discus',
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

    _add_feeders(meet, meets, participants, individual, ordered)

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


# ---------------------------------------------------------------- the one Results page
# /meets?year=&gender=&meet=&event=&school= (routes: main_routes.meets_page;
# its content alone from /api/meets/view). A meet is named by level and
# number ("state", "regional-2", "sectional-14"), never by host: hosts rotate,
# so switching the year or gender keeps the visitor on the same meet.

PRIOR_ROUND = {'Regional': 'Sectional', 'State': 'Regional'}


def meet_key(meet) -> str:
    return 'state' if meet['meet_type'] == 'State' else f"{meet['meet_type'].lower()}-{meet['meet_num']}"


def parse_meet_key(key) -> Optional[tuple]:
    """'regional-2' -> ('Regional', 2); 'state' -> ('State', 1); else None."""
    key = (key or '').strip().lower()
    if key == 'state':
        return ('State', 1)
    level, _, num = key.partition('-')
    if level in ('sectional', 'regional') and num.isdigit() and int(num) > 0:
        return (TYPE_SLUGS[level], int(num))
    return None


def feeder_label(meet) -> str:
    """A meet as the feeder pills and the Meet menu's lists write it:
    "10 - West Lafayette" (no Sectional/Regional word); State is "State Meet"."""
    if meet['meet_type'] == 'State':
        return 'State Meet'
    return f"{meet['meet_num']}" + (f" - {meet['host']}" if meet.get('host') else '')


def _add_feeders(meet, meets, participants, individual, events) -> None:
    """Each result's feeder at a Regional (its Sectional) or State (its
    Regional), read from the prior round's results: the meet where the
    athlete had that event, else any event; a relay, the meet where its
    school ran that relay, else any meet its school entered. None when there
    is no match (a callback, a substitute, a gap in the archive)."""
    prior_type = PRIOR_ROUND.get(meet['meet_type'])
    if not prior_type:
        return
    prior = {m['meet_id']: m for m in meets if m['meet_type'] == prior_type}
    if not prior:
        return
    ids = ','.join(str(int(i)) for i in prior)
    athletes = {r['athlete_id'] for r in individual}
    by_event, by_athlete = {}, {}
    if athletes:
        aids = ','.join(str(int(a)) for a in athletes)
        for r in _rows(f"select athlete_id, event, meet_id from athlete_result "
                       f"where meet_id in ({ids}) and athlete_id in ({aids})"):
            by_event.setdefault((r['athlete_id'], r['event']), r['meet_id'])
            by_athlete.setdefault(r['athlete_id'], r['meet_id'])
    relay_event = {}
    for r in _rows(f"select school_id, event, meet_id from relay_result where meet_id in ({ids})"):
        relay_event.setdefault((r['school_id'], r['event']), r['meet_id'])
    school_meet = {}
    for mid in prior:
        for s in participants.get(mid, ()):
            school_meet.setdefault(s, mid)

    def pill(mid):
        # Named by its host ("Plainfield") -- how people know the meet; a
        # number beside it read like a seed or a place. The full name is
        # the title.
        m = prior.get(mid)
        if not m:
            return None
        return dict(key=meet_key(m), label=m['host'] or f"{prior_type} {m['meet_num']}",
                    title=f"{prior_type} {feeder_label(m)}")

    for e in events:
        e['feeder_type'] = prior_type
        for row in e['final'] + e['prelim']:
            if row.get('relay'):
                mid = relay_event.get((row['school_id'], e['name'])) or school_meet.get(row['school_id'])
            else:
                mid = by_event.get((row['athlete_id'], e['name'])) or by_athlete.get(row['athlete_id'])
            row['feeder'] = pill(mid)


def default_season() -> Optional[int]:
    """The latest season with any posted results (Boys or Girls)."""
    seasons = meet_seasons()
    for year in seasons:
        if any(meets_index(year, g)['has_results'] for g in ('Boys', 'Girls')):
            return year
    return seasons[0] if seasons else None


def default_gender(year: int) -> str:
    """Boys, unless only Girls have results posted that season."""
    if meets_index(year, 'Boys')['has_results'] or not meets_index(year, 'Girls')['has_results']:
        return 'Boys'
    return 'Girls'


def _posted(year: int, gender: str) -> Dict[str, bool]:
    """{meet key: has results} for one season and gender."""
    meets, participants, *_ = _season(year, gender)
    return {meet_key(m): bool(participants.get(m['meet_id'])) for m in meets}


def default_meet_key(year: int, gender: str) -> Optional[str]:
    """The latest posted meet: State, else the highest-numbered posted
    Regional, else the first posted Sectional. None if nothing is posted."""
    posted = [k for k, ok in _posted(year, gender).items() if ok]
    if 'state' in posted:
        return 'state'
    for level in ('regional', 'sectional'):
        nums = sorted(int(k.split('-')[1]) for k in posted if k.startswith(level + '-'))
        if nums:
            return f"{level}-{nums[-1] if level == 'regional' else nums[0]}"
    return None


@lru_cache(maxsize=16)
def meets_menu(year: int) -> Dict[str, Any]:
    """The MEET / SCHOOL menu for one season, for the page script: per gender,
    State and each Regional with the Sectionals that feed it (Boys and Girls
    differ: hosts and alignments are their own), each meet with whether it is
    posted and the schools that entered it -- so typing a school finds its
    playoff path. Schools are indexes into one [id, name] list.

    {year, schools: [[id, name], ...],
     genders: {Boys: {state, regionals: [meet + sectionals: [meet, ...]], other: [meet, ...]}, Girls: ...}}
    meet: {key, type, num, host, posted, schools: [i, ...]}"""
    schools: List[list] = []
    index: Dict[int, int] = {}

    def school_ids(ids):
        out = []
        for sid in ids:
            if sid not in index:
                index[sid] = len(schools)
                schools.append([sid, names_all.get(sid, '')])
            out.append(index[sid])
        return sorted(out)

    names_all: Dict[int, str] = {}
    genders = {}
    for gender in ('Boys', 'Girls'):
        meets, participants, names, scores, feeds = _season(year, gender)
        names_all.update(names)

        def item(m):
            return dict(key=meet_key(m), type=m['meet_type'], num=m['meet_num'], host=m['host'] or '',
                        posted=bool(participants.get(m['meet_id'])),
                        schools=school_ids(participants.get(m['meet_id'], ())))

        state = next((item(m) for m in meets if m['meet_type'] == 'State'), None)
        regionals, placed = [], set()
        for r in (m for m in meets if m['meet_type'] == 'Regional'):
            secs = [s for s in meets if s['meet_type'] == 'Sectional' and feeds.get(s['meet_id']) == r['meet_id']]
            placed.update(s['meet_id'] for s in secs)
            regionals.append(dict(item(r), sectionals=[item(s) for s in secs]))
        other = [item(s) for s in meets if s['meet_type'] == 'Sectional' and s['meet_id'] not in placed]
        genders[gender] = dict(state=state, regionals=regionals, other=other)
    return dict(year=year, schools=schools, genders=genders)


def _meet_path(year: int, gender: str, key: str) -> Optional[Dict[str, Any]]:
    """What sits with a meet's title: its playoff path and the meets either
    side of it. steps: the path from this meet on -- a Sectional: [Sectional
    6] -> [Regional 2] -> [State]; a Regional: [Regional 2] -> [State] -- each
    {key, text, title (with host), posted, current}. prev/next: the posted
    meets of the same level either side of this one (Regionals 1..8, or every
    Sectional by number), wrapping around -- "< R3" / "R5 >" beside the
    title; None when there is nothing to step to. None at State (nothing
    shown there) or for a meet not in the menu."""
    t = meets_menu(year)['genders'].get(gender) or {}
    state = t.get('state')
    if key == 'state' or not t:
        return None

    def link(m, text):
        title = 'State Meet' if m['type'] == 'State' else f"{m['type']} {m['num']}" + (f" - {m['host']}" if m['host'] else '')
        return dict(key=m['key'], text=text, title=title, posted=m['posted'], current=m['key'] == key)

    sectionals = [s for r in t['regionals'] for s in r['sectionals']] + list(t.get('other', ()))
    level = list(t['regionals']) if key.startswith('regional') else sectionals
    me = next((m for m in level if m['key'] == key), None)
    if not me:
        return None
    regional = me if me['type'] == 'Regional' else \
        next((r for r in t['regionals'] if any(s['key'] == key for s in r['sectionals'])), None)
    steps = [] if me['type'] == 'Regional' else [link(me, f"Sectional {me['num']}")]
    if regional:
        steps.append(link(regional, f"Regional {regional['num']}"))
    if state:
        steps.append(link(state, 'State'))
    posted = sorted((m for m in level if m['posted']), key=lambda m: m['num'])
    i = next((j for j, m in enumerate(posted) if m['key'] == key), None)
    step = (lambda d: link(m := posted[(i + d) % len(posted)], f"{m['type'][0]}{m['num']}")) \
        if i is not None and len(posted) > 1 else (lambda d: None)
    return dict(steps=steps, prev=step(-1), next=step(1))


def season_champions(year: int, gender: str) -> Dict[str, Any]:
    """One gender's champions for a season, for the Results page's landing
    view: the State meet's top three teams, and each Regional's and
    Sectional's team champion(s) -- ties share the title -- grouped as the
    tournament runs (each Regional with the Sectionals that fed it).
    Each meet {key, num, host, posted, winners: [{school_id, name, logo,
    points}]}; State also carries top (its top three)."""
    idx = meets_index(year, gender)

    def meet(m):
        return dict(key=meet_key(m), num=m['meet_num'], host=m['host'], posted=m['has_results'],
                    winners=m['winners'])

    state = idx['state']
    return dict(gender=gender,
                state=dict(meet(state), top=state['top'][:3]) if state else None,
                regionals=[dict(meet(r), sectionals=[meet(x) for x in r['sectionals']]) for r in idx['regionals']],
                other=[meet(x) for x in idx['unplaced']])


def meets_view(year: Optional[int], gender: Optional[str], key: Optional[str]) -> Dict[str, Any]:
    """What the Results page shows under its header.

    No meet chosen (the page's landing): mode 'season' -- the season's
    champions (season_champions): both State podiums, each opening its
    gender's Regional and Sectional champions; year defaults to the latest
    season, gender stays unset (choosing one only narrows the MEET box).
    A meet chosen: mode 'meet' -- that meet (d = meet_detail). Unset or
    unposted choices fall back -- Boys (or Girls if only Girls are posted),
    the same meet if it is posted, else the latest posted meet.
    mode 'empty': nothing posted for that season (and gender) yet."""
    seasons = meet_seasons()
    if year not in seasons:
        year = default_season()
    gender = gender if gender in ('Boys', 'Girls') else None
    view = dict(year=year, gender=gender, key=None, seasons=seasons, mode='empty', d=None,
                title='Meet Results', heading=None, message=None, meet_label=None, path=None, season=None)
    if not year:
        view['message'] = 'No meets found.'
        return view
    if not parse_meet_key(key):
        champs = [season_champions(year, g) for g in ('Boys', 'Girls')]
        champs = [c for c in champs if c['state'] or c['regionals'] or c['other']]
        if not champs:
            view['message'] = f"No results have been posted for {year} yet."
            return view
        heading = f"{year} Season Recap"
        view.update(mode='season', season=champs, heading=heading, title=f"{heading} - Meet Results")
        return view
    gender = gender or default_gender(year)
    view['gender'] = gender
    posted = _posted(year, gender)
    parsed = parse_meet_key(key)
    if not parsed or not posted.get(key.lower()):
        key = default_meet_key(year, gender)
        parsed = parse_meet_key(key)
    if not parsed:
        view['message'] = f"No {gender.lower()} results have been posted for {year} yet."
        return view
    d = meet_detail(year, gender, *parsed)
    m = d['meet']
    heading = f"{year} {gender} {meet_title(*parsed)}" + (f" – {m['host']}" if m.get('host') and parsed[0] != 'State' else '')
    label = f"{gender} · " + ('State Meet' if parsed[0] == 'State' else f"{parsed[0]}: {feeder_label(m)}")
    view.update(mode='meet', d=d, key=key.lower(), heading=heading, title=heading, meet_label=label,
                path=_meet_path(year, gender, key.lower()))
    return view
