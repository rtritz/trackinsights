"""Search, Sectional Trends and the hypothetical-mark API."""
from app import db
from app.models import AthleteResult
from app.queries.search import MAX_QUERY_WORDS, search_bar


# ---- search -----------------------------------------------------------------

def test_search_finds_a_school_and_its_athletes(app):
    with app.app_context():
        results = search_bar('alpha')
    names = [r.get('name') for r in results]
    assert 'Alpha High' in names
    # Schools come before athletes when both match.
    kinds = [r.get('type') for r in results]
    assert kinds.index('school') == 0


def test_search_matches_an_athlete_by_full_name(app):
    with app.app_context():
        results = search_bar('aaron sprinter')
    assert any(r.get('type') == 'athlete' and r.get('id') == 101 for r in results)


def test_a_huge_query_is_cut_down_not_expanded(app, client):
    # A pasted paragraph would otherwise expand into hundreds of LIKE scans.
    response = client.get('/api/search?q=' + '+'.join(['alpha'] * 200))
    assert response.status_code == 200
    assert MAX_QUERY_WORDS <= 6


# ---- Sectional Trends -------------------------------------------------------

def test_sectional_trends_rows_and_the_8th_best_mark(client):
    data = client.get('/api/sectional-trends?gender=Boys&event=100%20Meters').get_json()
    seasons = {row['season']: row for row in data['rows']}
    assert set(seasons) == {2023, 2024}
    # 2024 boys sectional 100m bests: 10.60, 10.70, 10.70, 10.90 -> median 10.70;
    # fewer than eight marks, so the "8th-best" is the last of them.
    assert seasons[2024]['median_raw'] == 10.7
    assert seasons[2024]['cutoff_raw'] == 10.9


def test_an_nt_mark_does_not_move_the_median(app, client):
    with app.app_context():
        db.session.add(AthleteResult(athlete_id=104, meet_id=4, event='100 Meters', result_type='Final',
                                     result='NT', result2=9999, place=None, grade='SR'))
        db.session.commit()
    data = client.get('/api/sectional-trends?gender=Boys&event=100%20Meters').get_json()
    season = next(r for r in data['rows'] if r['season'] == 2024)
    assert season['median_raw'] == 10.7 and season['cutoff_raw'] == 10.9


def test_sectional_trends_needs_gender_and_event(client):
    assert client.get('/api/sectional-trends?gender=Boys').status_code == 400


# ---- hypothetical marks -----------------------------------------------------

def test_a_hypothetical_mark_is_ranked_among_real_ones(client):
    response = client.get('/api/hypothetical-rank?event=100%20Meters&time=10.65&gender=Boys&year=2024&meet_type=Sectional')
    assert response.status_code == 200
    data = response.get_json()
    overall = data['rankings']['overall']
    # 10.60 is the only better 2024 boys sectional mark.
    assert overall['rank'] == 2


def test_a_hypothetical_request_without_a_mark_is_rejected(client):
    response = client.get('/api/hypothetical-rank?event=100%20Meters&gender=Boys&year=2024')
    assert response.status_code == 400
    assert 'error' in response.get_json()


def test_a_school_searched_by_its_full_name_beats_its_athletes(app):
    # Every Alpha High athlete matches "alpha high" through their school; the
    # school itself is the strong match and must come first.
    with app.app_context():
        results = search_bar('Alpha High')
    assert (results[0]['type'], results[0]['name']) == ('school', 'Alpha High')
    assert all(r['type'] == 'athlete' for r in results[1:])


def test_stronger_matches_rank_higher(app):
    from app.queries.search_scoring import match_score
    exact = match_score(['park', 'tudor'], ['park', 'tudor'])
    longer = match_score(['park', 'tudor'], ['park', 'tudor', 'academy'])
    prefix = match_score(['par'], ['park', 'tudor'])
    typo = match_score(['parkk'], ['park', 'tudor'])
    via_school = match_score(['park', 'tudor'], ['anna', 'lloyd'], ['park', 'tudor'])
    assert exact > longer > prefix > typo > via_school
    assert match_score(['zzz'], ['park', 'tudor']) is None
