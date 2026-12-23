"""The checks that stand between a rebuild and a deploy.

build_all --check (docs/deploy.sh's gate), get_cache's validation of a
downloaded cache, and docs/check_cache.py (the Vercel build's gate).
"""
import hashlib
import importlib.util
import os
import sqlite3

import pytest

from app.jobs import get_cache
from common import cache_db

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _make_db(path, tables, meta=None):
    conn = sqlite3.connect(path)
    for table in tables:
        conn.execute(f'CREATE TABLE {table} (key TEXT, value TEXT)')
    for key, value in (meta or {}).items():
        conn.execute('INSERT INTO meta VALUES (?, ?)', (key, value))
    conn.commit()
    conn.close()


# ---- build_all --check -------------------------------------------------------

def test_check_says_never_built_when_the_cache_is_missing(tmp_path, monkeypatch, capsys):
    from app.jobs import build_all
    monkeypatch.setattr(cache_db, 'CACHE_DB_PATH', str(tmp_path / 'missing.db'))
    assert build_all.check() == 2
    assert 'NOT BUILT' in capsys.readouterr().out


# ---- get_cache: is a download a cache this code can read? -------------------

def test_get_cache_accepts_a_cache_with_every_table(tmp_path):
    path = str(tmp_path / 'good.db')
    _make_db(path, sorted(get_cache.REQUIRED_TABLES))
    get_cache._check(path)  # no error


def test_get_cache_rejects_an_old_cache_and_a_non_database(tmp_path):
    old = str(tmp_path / 'old.db')
    _make_db(old, ['meta', 'rankings'])
    with pytest.raises(ValueError, match='missing'):
        get_cache._check(old)
    junk = tmp_path / 'junk.db'
    junk.write_bytes(b'<html>not found</html>')
    with pytest.raises(ValueError, match='not a SQLite'):
        get_cache._check(str(junk))


# ---- docs/check_cache.py (Vercel) -------------------------------------------

@pytest.fixture()
def check_cache(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('check_cache', os.path.join(REPO, 'docs', 'check_cache.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    track = tmp_path / 'Track.db'
    track.write_bytes(b'results v1')
    monkeypatch.setattr(cache_db.CONST, 'DB_PATH', str(track))
    cache_db._hash_for.cache_clear()
    monkeypatch.setattr(module, 'CACHE_DB', str(tmp_path / 'dashboard_cache.db'))
    monkeypatch.delenv('ALLOW_STALE_CACHE', raising=False)
    return module, track


def test_vercel_check_passes_a_cache_built_from_this_track_db(check_cache):
    # Stamped exactly as build_all stamps it (cache_db.stamp): the Vercel gate
    # and the app must agree on the fingerprint. (They once didn't -- the stamp
    # gained the standards and every Vercel build failed as "stale".)
    module, _track = check_cache
    _make_db(module.CACHE_DB, ['meta'])
    conn = sqlite3.connect(module.CACHE_DB)
    cache_db.stamp(conn)
    conn.commit()
    conn.close()
    assert module.main() == 0


def test_vercel_check_catches_a_changed_track_db(check_cache):
    module, track = check_cache
    _make_db(module.CACHE_DB, ['meta'], {'source_hash': cache_db.source_hash()})
    track.write_bytes(b'results v2 -- a corrected mark')
    cache_db._hash_for.cache_clear()
    assert module.main() == 1


def test_vercel_check_stops_a_stale_cache_unless_allowed(check_cache, monkeypatch):
    module, _track = check_cache
    _make_db(module.CACHE_DB, ['meta'], {'source_hash': 'built-from-something-else'})
    assert module.main() == 1
    monkeypatch.setenv('ALLOW_STALE_CACHE', '1')
    assert module.main() == 0


def test_vercel_check_stops_when_the_cache_is_missing(check_cache):
    module, _track = check_cache
    assert module.main() == 2
