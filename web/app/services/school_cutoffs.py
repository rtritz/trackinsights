"""Advancement cuts and "short by" gaps for the school page.

Where each of a school's meets drew its line to the next round, and how far
each athlete's last mark was from it. The rule itself -- top 3, the 3
Participant Standard, then a fill to the field size -- is common/advancement.py;
this module applies it to one school's meets. Split out of school_page.py.
"""
from collections import defaultdict

from common import advancement
from common.const import CONST
from common.standards import get_state_standard
from .. import db
from ..models import Athlete, AthleteResult, Event, Meet, RelayResult
from ..queries.formatting import _format_gap_display, _format_result_display
from ..queries.school_dashboard import _event_groups
from ..queries.shared import REGIONAL_SECTIONAL_GROUPS
from .school_page_memo import _memo, _valid


def _rule_cut(finals, spots, standard, field):
    """(value, place, path) of the advancement cut for one event's pool, or None.

    The official rule, from common/advancement.py: the top 3 of each final
    advance; the open spots beyond them go to every mark meeting the standard,
    and if those are too few, to the next-best marks. So the cut is the
    standard when it alone fills the spots, otherwise the mark in the last
    spot. None when the pool could not fill the spots -- everyone advanced.
    Hand times cannot take an open spot. No finals in the pool at all: no cut.
    """
    if not finals:
        return None
    others = sorted((r for r in finals if r['place'] > advancement.AUTO_PLACES
                     and _valid(r['value'], r['field']) and r.get('fat', True)),
                    key=lambda r: r['value'], reverse=field)
    cut = advancement.rule_cut([r['value'] for r in others], spots, standard, not field)
    if cut is None or cut[1] == 'closed':
        return None
    value, path = cut
    if path == 'standard':
        return value, None, 'standard'
    place = next((r['place'] for r in others if r['value'] == value), None)
    return value, place, 'fill'


def _season_records(gender, year):
    """Statewide meets and placed final marks for one season (same for every school)."""
    def build():
        regional_meets = [tuple(r) for r in db.session.query(Meet.meet_id, Meet.meet_num).filter(
            Meet.year == year, Meet.gender == gender, Meet.meet_type == 'Regional').all()]
        sectional_meets = [tuple(r) for r in db.session.query(Meet.meet_id, Meet.meet_num).filter(
            Meet.year == year, Meet.gender == gender, Meet.meet_type == 'Sectional').all()]
        individual = (db.session.query(AthleteResult.athlete_id, AthleteResult.event, AthleteResult.meet_id,
                        AthleteResult.place, AthleteResult.result2, AthleteResult.result_type,
                        Meet.meet_type, Event.event_type, AthleteResult.result)
            .join(Meet, Meet.meet_id == AthleteResult.meet_id)
            .join(Athlete, Athlete.athlete_id == AthleteResult.athlete_id)
            .join(Event, Event.event == AthleteResult.event)
            .filter(Meet.year == year, Meet.gender == gender, Athlete.gender == gender,
                    Meet.meet_type.in_(CONST.MEET_TYPE.ALL)).all())
        relay = (db.session.query(RelayResult.school_id, RelayResult.event, RelayResult.meet_id,
                  RelayResult.place, RelayResult.result2, Meet.meet_type, RelayResult.result)
            .join(Meet, Meet.meet_id == RelayResult.meet_id)
            .filter(Meet.year == year, Meet.gender == gender, Meet.meet_type.in_(CONST.MEET_TYPE.ALL)).all())
        records = [dict(key=('athlete', r[0], r[1]), event=r[1], meet_id=r[2], place=r[3],
                        value=r[4], final=r[5] == 'Final', stage=r[6], field=r[7] == 'Field',
                        fat=advancement.is_fat(r[8]))
                   for r in individual]
        records += [dict(key=('relay', r[0], r[1]), event=r[1], meet_id=r[2], place=r[3],
                         value=r[4], final=True, stage=r[5], field=False,
                         fat=advancement.is_fat(r[6])) for r in relay]
        # Placed final marks by meet: what a cut's pool is built from.
        finals_by_meet = defaultdict(list)
        for row in records:
            if row['final'] and row['place'] and row['place'] > 0:
                finals_by_meet[row['meet_id']].append(row)
        return regional_meets, sectional_meets, records, dict(finals_by_meet)
    return _memo('season_records', (gender, year), build)


def _cutoffs(gender, year, school_rows):
    """Advancement cuts for the meets this school competed in.

    IHSAA rules (2023 on), the same at both steps: the top 3 in each final
    advance, plus anyone meeting that year's 3 Participant Standard; if too few
    meet it, the next-best marks fill the field (16 per regional, drawn from its
    four feeder sectionals; 27 at State through 2025 and 30 from 2026, drawn
    from all eight regionals).

    The cut is computed from every final mark in the pool by that rule (see
    _rule_cut), not from who actually showed up at the next meet: scratches
    and alternates would otherwise move it (e.g. a 13.36 alternate in a pool
    whose rule cut was 12.85).
    """
    sectionals = {r['meet_id'] for r in school_rows if r['meet_type'] == 'Sectional'}
    regional_ids = {r['meet_id'] for r in school_rows if r['meet_type'] == 'Regional'}
    sectional_numbers = {r['meet_id']: r['meet_num'] for r in school_rows if r['meet_type'] == 'Sectional'}
    sectional_nums = {r['meet_num'] for r in school_rows if r['meet_type'] == 'Sectional' and r['meet_num'] is not None}
    regional_nums = {number for number, feeders in REGIONAL_SECTIONAL_GROUPS.items()
                     if sectional_nums.intersection(feeders)}
    regional_meets, sectional_meets, _records, finals_by_meet = _season_records(gender, year)
    if len(regional_nums) == 1:
        regional_ids.update(m_id for m_id, num in regional_meets if num in regional_nums)
    # Each of our sectionals shares its pool (and so its cut) with every
    # sectional feeding the same regional.
    sectional_pools = {}
    sectional_regional = {}
    for meet_id, number in sectional_numbers.items():
        mapped = [regional for regional, feeders in REGIONAL_SECTIONAL_GROUPS.items() if number in feeders]
        if len(mapped) == 1:
            sectional_regional[meet_id] = mapped[0]
            feeders = REGIONAL_SECTIONAL_GROUPS[mapped[0]]
            sectional_pools[meet_id] = {m_id for m_id, num in sectional_meets if num in feeders} | {meet_id}
        else:
            # Without a known feeder group the pool is our sectional alone.
            sectional_pools[meet_id] = {meet_id}
    all_regionals = {m_id for m_id, _ in regional_meets} | regional_ids
    output = defaultdict(dict)
    for stage, meet_ids in (('Sectional', sectionals), ('Regional', regional_ids)):
        for meet_id in sorted(meet_ids):
            pool = sectional_pools[meet_id] if stage == 'Sectional' else all_regionals
            finals = defaultdict(list)
            for pool_meet in pool:
                for row in finals_by_meet.get(pool_meet, ()):
                    finals[row['event']].append(row)
            # Open spots beyond the top 3s: the pool's feeder meets x 3 come off
            # the field size (16 - 12 = 4 into a regional; 27 - 24 or 30 - 24 into
            # State). A sectional with no known feeder group is a pool of one.
            if stage == 'Sectional':
                feeders = advancement.SECTIONALS_PER_REGIONAL if meet_id in sectional_regional else 1
            else:
                feeders = advancement.REGIONALS
            for group, names in _event_groups(gender):
                for event in names:
                    field = group in ('Jumps', 'Throws')
                    standard = get_state_standard(gender, event, year)
                    # A tie for 3rd takes a fill spot (the field size is the total).
                    spots = advancement.open_spots(stage, year, feeders, extra_autos=advancement.tied_auto_extra(
                        (r['meet_id'], r['place']) for r in finals.get(event, [])))
                    cut = _rule_cut(finals.get(event, []), spots, standard, field)
                    if cut is not None:
                        value, place, path = cut
                        output[event].setdefault(stage, []).append(dict(value=value, place=place,
                            mark=_format_result_display(value, 'Field' if field else 'Track'),
                            meet_id=meet_id, path=path,
                            # The Regional a Sectional cut sends athletes to, so the
                            # chart can say "Regional 5 cut" (None if unmapped).
                            regional=sectional_regional.get(meet_id) if stage == 'Sectional' else None))
    return output


def _result_gap(row, source, cuts):
    """How far the athlete's last mark was from qualifying for the next round:
    a Sectional mark against its Regional cut (shown in the Regional column),
    a Regional mark against its State cut (shown in the State column). Only
    qualifying is measured, so a mark at State gets no gap."""
    for key in ('cutoff_display', 'cutoff_path', 'cutoff_value', 'gap_display', 'gap_value', 'gap_stage'):
        row[key] = None
    row['qualified_did_not_compete'] = row['tied_cutoff'] = False
    stages = row.get('stages') or {}
    if not stages or row.get('entry_type') == 'none':
        return
    stage = max(stages, key=CONST.MEET_TYPE.ALL.index)
    row['final_stage'] = stage
    cell = stages[stage]
    matching = [r for r in source if r['event'] == row['event']
                and r['athlete_id'] == row.get('athlete_id') and r['meet_type'] == stage]
    # Multiple meets in one stage cannot be reliably associated with a cell,
    # which carries no meet id. Do not select an arbitrary cutoff.
    if len(matching) != 1:
        return
    raw = matching[0]
    field = raw['event_type'] == 'Field'
    value = cell.get('result_value')
    if not cell.get('has_mark') or not _valid(value, field):
        return
    if stage == 'State':
        return  # nothing further to qualify for
    candidates = [cut for cut in cuts.get(row['event'], {}).get(stage, [])
                  if cut['meet_id'] == raw['meet_id'] and _valid(cut['value'], field)]
    if len(candidates) != 1:
        return
    cut = candidates[0]
    # A mark at or better than the cut has no "short by" (it may not have
    # counted, e.g. a prelim); report the cut but no gap.
    if (value >= cut['value']) if field else (value <= cut['value']):
        row.update(cutoff_display=cut['mark'], cutoff_path=cut['path'], cutoff_value=cut['value'])
        return
    gap = abs(value - cut['value'])
    gap_stage = {'Sectional': 'Regional', 'Regional': 'State'}.get(stage)
    row.update(cutoff_display=cut['mark'], cutoff_path=cut['path'], cutoff_value=cut['value'],
               gap_value=gap, gap_display=_format_gap_display(gap, 'Field' if field else 'Track'),
               gap_stage=gap_stage)
