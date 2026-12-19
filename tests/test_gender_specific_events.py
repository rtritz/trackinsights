"""The gender-conditional paths, which had no data to run against.

The fixture was Boys-only, so every branch that asks "is this the girls' side?"
was dead in the test suite -- including the hurdle lists, which are the one place
the two genders genuinely run different events: 100 Hurdles for girls, 110 for
boys, and 300 Hurdles for both.
"""
import pytest

from common.const import CONST


def test_a_girls_athlete_dashboard_renders(client):
    """Athlete 111 runs the 100 Hurdles -- a girls-only event."""
    response = client.get('/athlete-dashboard/111')
    assert response.status_code == 200
    assert b'Maya' in response.data


def test_the_api_answers_for_a_girls_athlete(client):
    response = client.get('/api/athletes/111/dashboard')
    assert response.status_code == 200
    payload = response.get_json()
    assert payload['athlete']['gender'] == CONST.GENDER.GIRLS


def test_percentiles_can_be_asked_for_the_girls_hurdle(client):
    response = client.get('/api/percentiles?events=100+Hurdles&genders=Girls')
    assert response.status_code == 200
    assert 'rows' in response.get_json()


def test_search_finds_a_girls_athlete(client):
    response = client.get('/api/search?q=Maya')
    assert response.status_code == 200
    names = [row.get('name', '') for row in response.get_json()]
    assert any('Maya' in name for name in names), names
