"""Meet results: the Meets index and one meet's page."""

from app.queries.meet_results import meet_detail, meets_index


def test_team_scores_split_ties_and_rank_by_points(app):
    # 2024 girls Sectional 1: a tie for 2nd in the 100 splits 8+6 between
    # Alpha and Beta; Alpha adds 100H (10), shot put 3rd (6) and the 4x400 (10).
    with app.app_context():
        d = meet_detail(2024, 'Girls', 'Sectional', 1)
    scores = [(t['name'], t['points'], t['rank']) for t in d['teams']]
    assert scores == [('Alpha High', 33.0, 1), ('Beta High', 25.0, 2), ('Gamma High', 10.0, 3)]


def test_events_in_fixed_order_with_tied_places(app):
    with app.app_context():
        d = meet_detail(2024, 'Girls', 'Sectional', 1)
    assert [e['name'] for e in d['events']] == ['100 Meters', '100 Hurdles', '300 Hurdles', '4 x 400 Relay', 'Shot Put']
    hundred = d['events'][0]
    assert [r['place_label'] for r in hundred['final']] == ['1st', '2nd', '2nd']
    relay = next(e for e in d['events'] if e['relay'])
    assert relay['final'][0]['school'] == 'Alpha High' and 'legs' not in relay['final'][0]


def test_prelim_only_athletes_are_listed_apart(app):
    with app.app_context():
        d = meet_detail(2024, 'Girls', 'State', 1)
    hurdles = next(e for e in d['events'] if e['name'] == '100 Hurdles')
    assert hurdles['final'] == [] and [r['name'] for r in hurdles['prelim']] == ['Maya Hurdle']


def test_index_nests_sectionals_under_the_regional_they_feed(app):
    with app.app_context():
        ix = meets_index(2024, 'Girls')
        d = meet_detail(2024, 'Girls', 'Sectional', 1)
    assert ix['state']['title'] == 'State Finals'
    assert [s['title'] for s in ix['regionals'][0]['sectionals']] == ['Sectional 1']
    assert d['next_round']['title'] == 'Regional 1'


def test_meet_routes(client):
    assert client.get('/meets').status_code == 200
    assert client.get('/meets?season=2024&gender=girls').status_code == 200
    page = client.get('/meets/2024/girls/sectional/1')
    assert page.status_code == 200 and b'Alpha High' in page.data
    assert client.get('/meets/2024/girls/sectional/9').status_code == 404
    assert client.get('/meets/2024/girls/district/1').status_code == 404
