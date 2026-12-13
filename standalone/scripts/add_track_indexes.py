"""Add the lookup indexes the site needs to Track.db. Safe to run again.

Track.db shipped with only its primary keys, so every lookup by meet, school or
season scanned whole tables (athlete_result has ~80k rows). These indexes cover
the site's common filters. They change no results -- only how fast SQLite finds
rows. Run this after rebuilding Track.db from scratch:

    python standalone/scripts/add_track_indexes.py

Afterwards Track.db's fingerprint has changed, so rebuild the precomputed data:
    cd web && python -m app.jobs.build_all --all
"""
import sqlite3

from common.const import CONST

INDEXES = [
    # A meet's results by event (meet pages, scoring, qualifier pools).
    "CREATE INDEX IF NOT EXISTS ix_athlete_result_meet_event ON athlete_result (meet_id, event, result_type)",
    # Statewide event lists (rankings, percentiles, trends).
    "CREATE INDEX IF NOT EXISTS ix_athlete_result_event ON athlete_result (event, result2)",
    # A school's athletes (school pages, team scoring joins).
    "CREATE INDEX IF NOT EXISTS ix_athlete_school ON athlete (school_id)",
    # A meet's relays, and a school's relays.
    "CREATE INDEX IF NOT EXISTS ix_relay_result_meet ON relay_result (meet_id, event)",
    "CREATE INDEX IF NOT EXISTS ix_relay_result_school ON relay_result (school_id)",
    # The relays an athlete ran on (relay_athlete's key starts with relay_id).
    "CREATE INDEX IF NOT EXISTS ix_relay_athlete_athlete ON relay_athlete (athlete_id)",
    # Meets by season (nearly every page starts here).
    "CREATE INDEX IF NOT EXISTS ix_meet_season ON meet (year, gender, meet_type, meet_num)",
]


def main(path=CONST.DB_PATH):
    conn = sqlite3.connect(path)
    try:
        with conn:
            for statement in INDEXES:
                conn.execute(statement)
        conn.execute("ANALYZE")
    finally:
        conn.close()
    print("indexes in place on %s" % path)


if __name__ == "__main__":
    main()
