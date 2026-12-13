"""IHSAA team scoring: the one implementation every page and script uses.

Sectionals and Regionals score the top 8 places, 10-8-6-5-4-3-2-1. The State
Finals score the top 9, 10-8-7-6-5-4-3-2-1 (verified against MileSplit's
official state team totals).

Ties: entrants tied at a place share the combined points of every scoring
place the tie covers. Two tied for 2nd at a sectional cover 2nd and 3rd, so
each gets (8 + 6) / 2 = 7. A tie that runs past the last scoring place shares
only the places that score.

Team standings rank schools by points with tied totals sharing a place
(1, 2, 2, 4) -- competition ranking, as every ranking on the site does.
"""
from __future__ import annotations

PLACE_POINTS = {1: 10, 2: 8, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 1}
STATE_PLACE_POINTS = {1: 10, 2: 8, 3: 7, 4: 6, 5: 5, 6: 4, 7: 3, 8: 2, 9: 1}


def points_table(meet_type):
    """The points by place for a meet type ('State' or anything else)."""
    return STATE_PLACE_POINTS if meet_type == 'State' else PLACE_POINTS


def scoring_places(meet_type):
    """How many places score: 9 at State, 8 elsewhere."""
    return len(points_table(meet_type))


def tied_points(table, place, tied=1):
    """Points for each of `tied` entrants who share `place`."""
    if not place or place < 1 or tied < 1:
        return 0
    covered = [table[p] for p in range(place, place + tied) if p in table]
    return sum(covered) / tied if covered else 0


def points_by_place(table, placements):
    """{entrant: points} for one event, from (entrant, place) pairs that use the
    recorded places (ties already share a place number)."""
    by_place = {}
    for entrant, place in placements:
        by_place.setdefault(place, []).append(entrant)
    points = {}
    for place, tied in by_place.items():
        value = tied_points(table, place, len(tied))
        for entrant in tied:
            points[entrant] = points.get(entrant, 0) + value
    return points


def points_by_mark(table, marks, lower_is_better):
    """{entrant: points} for one event, from (entrant, mark) pairs, placing
    entrants by mark (for projected meets). Equal marks tie."""
    ordered = sorted(marks, key=lambda item: item[1], reverse=not lower_is_better)
    points = {}
    index = 0
    while index < len(ordered):
        end = index
        while end + 1 < len(ordered) and ordered[end + 1][1] == ordered[index][1]:
            end += 1
        value = tied_points(table, index + 1, end - index + 1)
        if value:
            for entrant, _mark in ordered[index:end + 1]:
                points[entrant] = points.get(entrant, 0) + value
        index = end + 1
    return points


def competition_ranks(totals):
    """{entrant: rank} by points, highest first; equal totals share a rank.
    Totals are compared to 6 decimals, so split points like 10/3 that were
    added up in a different order still tie."""
    rounded = {entrant: round(value, 6) for entrant, value in totals.items()}
    first_index = {}
    for index, value in enumerate(sorted(rounded.values(), reverse=True), start=1):
        first_index.setdefault(value, index)
    return {entrant: first_index[value] for entrant, value in rounded.items()}
