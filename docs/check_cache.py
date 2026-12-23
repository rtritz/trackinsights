"""Is web/data/dashboard_cache.db built from this web/data/Track.db?

The Vercel build's freshness gate (vercel.json), the counterpart of the
`build_all --check` step in docs/deploy.sh. It uses only the standard library,
so it runs before any of the project's packages are installed:

    python3 docs/check_cache.py          # exit 0 current, 1 stale, 2 missing

The cache records a fingerprint of what it was built from (meta table,
`source_hash`, written by common/cache_db.stamp): Track.db's SHA-256 folded
together with the advancement standards. This script computes it with the
same function, common.cache_db.source_hash -- standard library only, so it
still runs before anything is installed -- so the two can never disagree
about the formula. A different fingerprint means new results (or standards)
were pushed without a rebuilt cache, and the site would serve old
rankings and school pages next to new results -- so the build stops. To ship
anyway (say, a template fix while results are mid-rebuild), set
ALLOW_STALE_CACHE=1 in the Vercel environment for that deploy.
"""
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DB = os.path.join(ROOT, 'web', 'data', 'dashboard_cache.db')

# The app's own fingerprint (Track.db + standards). common/ uses only the
# standard library, so importing it from the checkout needs no install.
sys.path.insert(0, ROOT)
from common.cache_db import source_hash  # noqa: E402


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
    current = source_hash()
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
