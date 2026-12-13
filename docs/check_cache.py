"""Is web/data/dashboard_cache.db built from this web/data/Track.db?

The Vercel build's freshness gate (vercel.json), the counterpart of the
`build_all --check` step in docs/deploy.sh. It uses only the standard library,
so it runs before any of the project's packages are installed:

    python3 docs/check_cache.py          # exit 0 current, 1 stale, 2 missing

The cache records the SHA-256 of the Track.db it was built from (meta table,
`source_hash`, written by common/cache_db.stamp). A different hash means new
results were pushed without a rebuilt cache, and the site would serve old
rankings and school pages next to new results -- so the build stops. To ship
anyway (say, a template fix while results are mid-rebuild), set
ALLOW_STALE_CACHE=1 in the Vercel environment for that deploy.
"""
import hashlib
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACK_DB = os.path.join(ROOT, 'web', 'data', 'Track.db')
CACHE_DB = os.path.join(ROOT, 'web', 'data', 'dashboard_cache.db')


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    if not os.path.isfile(CACHE_DB):
        print('check_cache: dashboard_cache.db is missing')
        return 2
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % CACHE_DB.replace('\\', '/'), uri=True)
        try:
            row = conn.execute("SELECT value FROM meta WHERE key = 'source_hash'").fetchone()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        print('check_cache: cannot read dashboard_cache.db (%s)' % exc)
        return 2
    built_from = row[0] if row else None
    current = file_hash(TRACK_DB)
    if built_from == current:
        print('check_cache: cache is current for this Track.db')
        return 0
    print('check_cache: STALE -- the cache was built from a different Track.db.')
    print('  Rebuild locally (cd web && python -m app.jobs.build_all), then push to publish it.')
    if os.environ.get('ALLOW_STALE_CACHE') == '1':
        print('  ALLOW_STALE_CACHE=1 is set, so the build continues.')
        return 0
    return 1


if __name__ == '__main__':
    sys.exit(main())
