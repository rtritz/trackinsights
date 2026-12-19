"""Report finals whose scraped places look inconsistent. Read-only.

Places in Track.db come straight from MileSplit (standalone/notebooks/
MS Scrapper.ipynb copies each result's `place`), and the site keeps them as
scraped so it matches the published results. This script doesn't change
anything; it lists the finals worth a look against the source:

  renumbered  a tie followed by the next number (1, 1, 2) instead of
              skipping (1, 1, 3) -- the places after the tie collect a few
              extra team points
  no-1st      a final with placed entrants but no 1st place
  tie-marks   entrants sharing a place with different marks (a High Jump or
              Pole Vault tie at the same height is normal; different heights
              aren't)
  unplaced    a valid mark in the final with no place (NULL or 0)
  all-invalid every mark in the final is NT/DNF/DQ, yet places were given

Run from the repo root:
    python standalone/scripts/check_places.py              # all seasons
    python standalone/scripts/check_places.py --year 2026
Writes standalone/scripts/logs/place_check.md and prints a summary.
"""

import argparse
import os
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from common.const import CONST  # noqa: E402


def _valid(value, field):
    if value is None:
        return False
    return value > 0 if field else 0 < value < 9999


def _finals(conn, year):
    where = "and m.year = ?" if year else ""
    args = (year,) if year else ()
    rows = conn.execute(f"""
        select m.meet_id, m.year, m.gender, m.meet_type, m.meet_num, m.host, ar.event,
               coalesce(e.event_type, 'Track'), a.first || ' ' || a.last, ar.result, ar.result2, ar.place
        from athlete_result ar join meet m on m.meet_id = ar.meet_id
        join athlete a on a.athlete_id = ar.athlete_id
        left join event e on e.event = ar.event
        where ar.result_type = 'Final' {where}
        union all
        select m.meet_id, m.year, m.gender, m.meet_type, m.meet_num, m.host, r.event,
               'Relay', s.school_name, r.result, r.result2, r.place
        from relay_result r join meet m on m.meet_id = r.meet_id
        join school s on s.school_id = r.school_id
        where 1 = 1 {where}""", args + args).fetchall()
    finals = defaultdict(list)
    for meet_id, yr, gender, mtype, num, host, event, etype, who, result, value, place in rows:
        finals[(meet_id, yr, gender, mtype, num, host, event)].append(
            dict(who=who, result=result, value=value, place=place, field=etype == "Field"))
    return finals


def check(conn, year=None):
    problems = []
    for key, entries in sorted(_finals(conn, year).items(), key=lambda kv: kv[0][1:]):
        meet_id, yr, gender, mtype, num, host, event = key
        label = f"{yr} {gender} {mtype}{'' if mtype == 'State' else ' ' + str(num)} {event}"
        placed = sorted((e for e in entries if e["place"] and e["place"] > 0), key=lambda e: e["place"])
        places = [e["place"] for e in placed]
        valid = [e for e in entries if _valid(e["value"], e["field"])]

        if placed and not valid:
            problems.append(("all-invalid", label, f"{len(placed)} placed, every mark NT/DNF/DQ"))
            continue
        if placed and 1 not in places:
            problems.append(("no-1st", label, f"places start at {places[0]}"))
        # Competition numbering: after k entrants share place p, the next is p + k.
        expected = None
        for i, p in enumerate(places):
            if i and places[i - 1] != p and expected is not None and p < expected:
                problems.append(("renumbered", label, f"places {places}"))
                break
            if i == 0 or places[i - 1] != p:
                expected = p + places.count(p)
        by_place = defaultdict(set)
        for e in placed:
            if _valid(e["value"], e["field"]):
                by_place[e["place"]].add(round(e["value"], 2))
        for p, values in sorted(by_place.items()):
            if len(values) > 1:
                problems.append(("tie-marks", label, f"place {p} shared by different marks"))
        unplaced = [e for e in valid if not e["place"] or e["place"] <= 0]
        if unplaced:
            problems.append(("unplaced", label, ", ".join(f"{e['who'].title()} {e['result']}" for e in unplaced[:4])))
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int)
    args = parser.parse_args()
    conn = sqlite3.connect(CONST.DB_PATH)
    problems = check(conn, args.year)
    out = os.path.join(os.path.dirname(__file__), "logs", "place_check.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    counts = defaultdict(int)
    for kind, _label, _detail in problems:
        counts[kind] += 1
    with open(out, "w", encoding="utf-8") as f:
        f.write("# Place check (read-only report)\n\n")
        f.write("Places come from MileSplit and are kept as scraped; these finals are worth checking against the source.\n\n")
        f.write("| Kind | Final | Detail |\n|---|---|---|\n")
        for kind, label, detail in problems:
            f.write(f"| {kind} | {label} | {detail} |\n")
    print(f"{len(problems)} findings -> {out}")
    for kind in ("renumbered", "no-1st", "tie-marks", "unplaced", "all-invalid"):
        print(f"  {kind:<12} {counts[kind]}")


if __name__ == "__main__":
    main()
