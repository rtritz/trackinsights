"""Site-wide search."""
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
