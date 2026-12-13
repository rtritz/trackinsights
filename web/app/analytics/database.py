"""Which Track.db the running app reads.

Not necessarily CONST.DB_PATH: Flask takes its URI from config.py, and the
test suite points it at a fixture. Code that opens the database directly
(sqlite3, pandas) must open this one, or a test answers with production rows --
and a fingerprint of the wrong file makes stale data look current.

Lives at the bottom layer (analytics) so analytics and queries both use it.
"""
from common.const import CONST


def active_db_path():
    """The SQLite file the app's configured database points at; CONST.DB_PATH
    outside an app (a script, a notebook)."""
    try:
        from flask import current_app
        uri = current_app.config.get('SQLALCHEMY_DATABASE_URI') or ''
    except Exception:  # no app context
        uri = ''
    if uri.startswith('sqlite:///'):
        return uri[len('sqlite:///'):]
    return CONST.DB_PATH
