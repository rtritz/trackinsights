"""IHSAA advancement: the one implementation every page uses.

The official rules (IHSAA, the same shape at both steps):

  To Regionals: 1st-3rd in each sectional final, plus anyone meeting the
  3 Participant Standard in the sectional final. If those are fewer than 16,
  the next best performances from the regional's four feeder sectionals are
  added to bring the event to 16.

  To State: 1st-3rd in each regional final, plus anyone meeting the standard in
  the regional final. If fewer than 3 (through 2025) / 6 (2026 on) meet the
  standard, the next best regional finishers are added to bring the event to
  27 (through 2025) / 30 (2026 on).

  Only fully automatic timing (FAT) advances.

Both State rules are "fill to the field size": 8 regionals x 3 automatic = 24,
and 24 + 3 = 27, 24 + 6 = 30, so "fewer than 3 (or 6) meet the standard" is
exactly "automatic + standard is below the field size". One formula covers all
three cases:

    open spots = field size - every automatic qualifier (3 per feeder meet,
                 plus anyone tied into an automatic place)
    advancing beyond the top 3 = every standard mark, and if those are fewer
                                 than the open spots, the next best marks
                                 until the spots are full (ties at the last
                                 spot all advance)

The field size is the total. A tie for 3rd sends both athletes (both are
automatic), and the extra one takes a spot from the fill: 13 automatic into a
regional leaves 3 fill spots, not 4. That is how the unofficial lists are
published -- before the meet, from the rule alone, never looking ahead to who
actually ran.

FAT: a hand time (a mark ending in "h") never takes a standard or fill spot.
A top-3 place still advances -- in the two 2024 sectionals whose timing failed,
the hand-timed top 3 did run at the regional.

Marks are result2 floats. Callers pass only valid final marks (no NT/DNF
sentinels, no prelims): advancement is decided in the final.
"""
from __future__ import annotations

AUTO_PLACES = 3
REGIONAL_FIELD_SIZE = 16
SECTIONALS_PER_REGIONAL = 4
REGIONALS = 8

SECTIONAL = 'Sectional'
REGIONAL = 'Regional'


def field_size(from_stage, year):
    """Entrants per event at the meet after `from_stage`, or None after State."""
    if from_stage == SECTIONAL:
        return REGIONAL_FIELD_SIZE
    if from_stage == REGIONAL:
        return 30 if int(year) >= 2026 else 27
    return None


def feeder_meets(from_stage):
    """How many meets share one pool of open spots: a regional's four feeder
    sectionals, or all eight regionals for State."""
    if from_stage == SECTIONAL:
        return SECTIONALS_PER_REGIONAL
    if from_stage == REGIONAL:
        return REGIONALS
    return 0


def open_spots(from_stage, year, feeders=None, extra_autos=0):
    """Spots beyond the automatic qualifiers: 16 - 12 = 4 into a regional;
    27 - 24 = 3 or 30 - 24 = 6 into State -- minus extra_autos, the athletes
    tied into an automatic place beyond 3 per meet (tied_auto_extra)."""
    size = field_size(from_stage, year)
    if size is None:
        return 0
    count = feeder_meets(from_stage) if feeders is None else feeders
    return max(0, size - AUTO_PLACES * count - extra_autos)


def tied_auto_extra(meet_places):
    """How many automatic qualifiers beyond 3 per meet a pool has: ties for an
    automatic place. meet_places: (meet, place) for every final in the pool."""
    per_meet = {}
    for meet, place in meet_places:
        if is_auto_place(place):
            per_meet[meet] = per_meet.get(meet, 0) + 1
    return sum(max(0, n - AUTO_PLACES) for n in per_meet.values())


def is_auto_place(place):
    """A top-3 finish in the final: advances whatever the mark."""
    return place is not None and 1 <= place <= AUTO_PLACES


def is_fat(result_text):
    """False for a hand time ("23.5h"), which cannot earn a standard or fill spot."""
    return not str(result_text or '').strip().lower().endswith('h')


def is_better(value, other, lower_is_better):
    return value < other if lower_is_better else value > other


def meets_standard(value, standard, lower_is_better):
    if standard is None or value is None:
        return False
    return value <= standard if lower_is_better else value >= standard


def rule_cut(marks, spots, standard, lower_is_better):
    """The advancement line for one event's pool of non-automatic marks.

    marks: the valid, FAT, final marks of everyone outside the top 3 in the
    pool, in any order. Returns (value, path) where path is:

      'standard' -- the standard alone fills (or overfills) the open spots, so
                    the line is the standard itself;
      'fill'     -- the line is the mark in the last open spot (anyone equal
                    to it advances too).

    None when the pool is smaller than the open spots: everyone in it
    advanced, so there is no line to fall short of.

    (None, 'closed') when there are no open spots and no standard to meet
    (automatic qualifiers filled the field, or a season whose standards are
    not entered yet): nobody outside the top 3 gets in.
    """
    if spots <= 0 and standard is None:
        return None, 'closed'
    ordered = sorted(marks, reverse=not lower_is_better)
    meeting = sum(1 for value in ordered if meets_standard(value, standard, lower_is_better))
    if standard is not None and meeting >= spots:
        return standard, 'standard'
    if spots <= 0 or len(ordered) < spots:
        return None
    return ordered[spots - 1], 'fill'


def advances(value, cut, lower_is_better):
    """Whether a non-automatic mark gets in against a rule_cut() result."""
    if cut is None:
        return True
    line, path = cut
    if path == 'closed':
        return False
    return value == line or is_better(value, line, lower_is_better)
