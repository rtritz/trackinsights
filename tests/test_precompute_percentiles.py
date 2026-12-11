"""The Percentiles page's ten views, precomputed into dashboard_cache.db.

/api/percentiles serves the stored table when the request is one of the views
the page offers (one gender, at most one grade, the default percentiles), and
computes anything else live.
"""
import pytest

from app.jobs import precompute_percentiles
from app.jobs.precompute_percentiles import artifact_name
from app.jobs.artifacts import write_artifact
from common import cache_db


@pytest.fixture()
def cache(tmp_path, monkeypatch):
    """A scratch cache, never the real web/data/dashboard_cache.db."""
    monkeypatch.setattr(cache_db, 'CACHE_DB_PATH', str(tmp_path / 'cache.db'))
    monkeypatch.setattr(cache_db, 'source_hash', lambda: 'HASH-1')
    return tmp_path


def test_artifact_names():
    assert artifact_name('Boys') == 'percentiles_boys_all'
    assert artifact_name('Girls', 'FR') == 'percentiles_girls_fr'


def test_page_views_are_served_from_the_cache(app, cache):
    write_artifact(artifact_name('Girls', 'SO'), {'rows': [{'marker': 'stored'}]})
    with app.test_client() as client:
        res = client.get('/api/percentiles?genders=Girls&grade_levels=SO&percentiles=25,50,75,95')
    assert res.status_code == 200
    assert res.get_json() == {'rows': [{'marker': 'stored'}]}


def test_other_requests_are_computed_live(app, cache):
    # A stored Boys table must not answer a request with a meet type in it.
    write_artifact(artifact_name('Boys'), {'rows': [{'marker': 'stored'}]})
    with app.test_client() as client:
        res = client.get('/api/percentiles?genders=Boys&meet_types=State&percentiles=25,50,75,95')
    assert res.status_code == 200
    assert res.get_json().get('rows') != [{'marker': 'stored'}]


def test_not_built_falls_back_to_live(app, cache):
    with app.test_client() as client:
        res = client.get('/api/percentiles?genders=Boys&percentiles=25,50,75,95')
    assert res.status_code == 200
    assert 'rows' in res.get_json()


def test_job_stores_all_ten_views_and_the_options(app, cache, monkeypatch):
    monkeypatch.setattr(precompute_percentiles, 'create_app', lambda: app)
    precompute_percentiles.main()
    names = set(cache_db.artifact_stamps())
    expected = {artifact_name(g, gr) for g in ('Boys', 'Girls') for gr in (None, 'FR', 'SO', 'JR', 'SR')}
    assert expected | {'percentiles_options'} <= names
    assert 'db_path' not in cache_db.load_artifact('percentiles_options')
