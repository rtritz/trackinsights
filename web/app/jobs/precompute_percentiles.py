"""
Precompute the Percentiles page into dashboard_cache.db.

The page offers a fixed set of views -- Boys or Girls, times All grades or one
grade -- each at the same four percentiles (25th, 50th, 75th, 95th) over every
season. That is ten tables, so all ten are built here and stored as artifacts;
/api/percentiles serves the stored JSON instead of scanning every result on each
request. Any other combination (an old link with a meet type, a custom list of
percentiles) still falls back to computing it live.

The tables pool all seasons, so each artifact is stamped against the whole of
Track.db: any change to the results marks them stale for build_all --check.

Run by build_all. On its own, from web/:
    python -m app.jobs.precompute_percentiles
"""

from app import create_app  # noqa: E402
from app.jobs.artifacts import write_artifact  # noqa: E402
from app.queries.percentiles import get_percentile_options, get_percentiles_report  # noqa: E402
from app.queries.shared import DEFAULT_PERCENTILES  # noqa: E402

GENDERS = ('Boys', 'Girls')
# None is "All grades".
GRADES = (None, 'FR', 'SO', 'JR', 'SR')


def artifact_name(gender, grade=None):
    """The stored name for one view: percentiles_boys_all, percentiles_girls_fr."""
    return 'percentiles_%s_%s' % (str(gender).lower(), (grade or 'all').lower())


OPTIONS_ARTIFACT = 'percentiles_options'


def main(years=None):  # years is unused: the tables cover every season
    app = create_app()
    with app.app_context():
        for gender in GENDERS:
            for grade in GRADES:
                payload = get_percentiles_report(
                    genders=[gender],
                    percentiles=list(DEFAULT_PERCENTILES),
                    grade_levels=[grade] if grade else None,
                )
                name = artifact_name(gender, grade)
                write_artifact(name, payload)
                print('  Stored: %s  (rows=%d)' % (name, payload.get('result_count', 0)))
        options = get_percentile_options()
        options.pop('db_path', None)   # a local file path has no business on a server
        write_artifact(OPTIONS_ARTIFACT, options)
        print('  Stored: %s' % OPTIONS_ARTIFACT)


if __name__ == '__main__':
    main()
