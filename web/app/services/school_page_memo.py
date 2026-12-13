"""Statewide work the school page shares across every school, memoized.

Split out of school_page.py: the page and its advancement cuts
(school_cutoffs.py) both use it. Values are cached only for the production
database and keyed by its version, so a rebuilt Track.db or cache is never
served stale and a test database never shares results.
"""
import math
import os
import threading
from collections import OrderedDict

from common import cache_db
from common.const import CONST
from .. import db
from ..queries.shared import _is_valid_postseason_mark


def _production_database():
    database = db.engine.url.database
    return bool(database) and database != ':memory:' and (
        os.path.normcase(os.path.realpath(database)) == os.path.normcase(os.path.realpath(CONST.DB_PATH)))


def _file_version(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


_SEASON_MEMO = OrderedDict()
_SEASON_MEMO_LOCK = threading.Lock()
# Most entries per kind, least recently used dropped first. The heavy kinds are
# per gender+season (4 = e.g. both teams for this season and last); dropping an
# older season only costs its next first view a rebuild.
_SEASON_MEMO_LIMITS = {'season_records': 4, '_individual_advancement': 4, '_relay_advancement': 4,
                       'distribution': 200, 'team_scores': 300}


def _data_version():
    """Changes whenever Track.db or the rankings cache is rebuilt."""
    return _file_version(CONST.DB_PATH), _file_version(cache_db.CACHE_DB_PATH)


def _memo(name, key, build):
    """Cache work that is the same for every school (statewide, per season).

    Only for the production database, keyed by its version, so a rebuilt
    database is never served stale and a test fixture never shares results.
    Each kind is capped (_SEASON_MEMO_LIMITS). Callers treat values as read-only.
    """
    if not _production_database():
        return build()
    full = (name, key, _data_version())
    with _SEASON_MEMO_LOCK:
        if full in _SEASON_MEMO:
            _SEASON_MEMO.move_to_end(full)
            return _SEASON_MEMO[full]
    value = build()  # outside the lock; two first visits may both build, harmlessly
    with _SEASON_MEMO_LOCK:
        _SEASON_MEMO[full] = value
        limit = _SEASON_MEMO_LIMITS.get(name, 200)
        same_kind = [k for k in _SEASON_MEMO if k[0] == name]
        for old in same_kind[:max(0, len(same_kind) - limit)]:
            del _SEASON_MEMO[old]
    return value


def _valid(value, field):
    return isinstance(value, (int, float)) and math.isfinite(value) and _is_valid_postseason_mark(value, 'Field' if field else 'Track')
