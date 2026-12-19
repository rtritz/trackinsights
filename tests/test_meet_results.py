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
    assert ix['state']['title'] == 'State Meet'
    assert [s['title'] for s in ix['regionals'][0]['sectionals']] == ['Sectional 1']
    assert d['next_round']['title'] == 'Regional 1'


def test_meet_routes(client):
    assert client.get('/meets').status_code == 200
    assert client.get('/meets/2024').status_code == 200
    assert client.get('/meets/2024/girls').status_code == 200
    assert client.get('/meets/2024/coed').status_code == 404
    assert client.get('/meets/1999').status_code == 404
    page = client.get('/meets/2024/girls/sectional/1')
    assert page.status_code == 200 and b'Alpha High' in page.data
    assert client.get('/meets/2024/girls/sectional/9').status_code == 404
    assert client.get('/meets/2024/girls/district/1').status_code == 404


def test_results_asks_boys_or_girls_before_loading_a_bracket(client):
    # /meets loads no bracket on a guess: the season's two State Meets, each
    # with a button into its bracket.
    page = client.get('/meets/2024').data
    assert b'Meet Results' in page and b'2024 Girls Tournament' in page
    assert b'href="/meets/2024/boys"' in page and b'href="/meets/2024/girls"' in page
    assert b'id="school-filter"' not in page


def test_bracket_title_names_the_season_and_gender(client):
    page = client.get('/meets/2024/girls').data
    assert b'2024 Girls Tournament' in page
    assert b'Sectional 1' in page
    # No season or Boys/Girls tabs: those were chosen on /meets.
    assert b'aria-label="Season"' not in page


def test_old_results_addresses_redirect(client):
    r = client.get('/meets?season=2024&gender=girls')
    assert r.status_code == 301 and r.headers['Location'].endswith('/meets/2024/girls')
    r = client.get('/meets?season=2024')
    assert r.status_code == 301 and r.headers['Location'].endswith('/meets/2024')


def test_meet_page_shares_the_header_with_its_meet_chosen(client):
    page = client.get('/meets/2024/girls/sectional/1').data
    assert b'id="meet-select"' in page
    assert b'value="/meets/2024/girls/sectional/1" selected' in page
    assert b'href="/meets/2024/girls"' in page   # back to the season
    assert b'aria-label="Season"' not in page


def test_tournament_page_has_school_playoff_path_data(client):
    # "Find your school" reads every meet -- its entered schools and team
    # standings -- and which Regional each Sectional feeds, from JSON.
    import json, re
    html = client.get('/meets/2024/girls').get_data(as_text=True)
    assert 'id="school-find"' in html and 'id="school-view"' in html
    assert 'href="/meets/2024"' in html   # back to the season's Boys/Girls choice
    data = json.loads(re.search(r'id="meet-data">(.*?)</script>', html, re.S).group(1))
    sec = [x for x in data['sectionals'] if x and 'Alpha High' in x['meet']['schools']][0]
    assert sec['meet']['label'].startswith('Sectional 1')
    assert sec['meet']['standings']['Alpha High'][0] == 1          # won it
    assert any(r['id'] == sec['regional'] for r in data['regionals'])
