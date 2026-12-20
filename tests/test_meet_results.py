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
    assert b'id="meet-menu"' in page
    # The meet on screen is marked in the menu; each Regional is listed once.
    import re
    menu = page.split(b'aria-label="Meets this season"', 1)[1].split(b'</nav>', 1)[0]
    assert re.search(rb'href="/meets/2024/girls/sectional/1"\s+class="[^"]*"\s+aria-current="page"', menu)
    assert menu.count(b'href="/meets/2024/girls/regional/1"') == 1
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
    sec = [x for x in data['sectionals'] if x and 'Alpha High' in x['meet']['standings']][0]
    assert sec['meet']['label'].startswith('Sectional 1')
    assert sec['meet']['standings']['Alpha High'][0] == 1          # won it
    assert any(r['id'] == sec['regional'] for r in data['regionals'])


def test_no_personal_best_from_a_no_time_mark():
    # An NT/DQ (result2 9999 for a race, 0 for a field event) is never picked
    # as a best mark; real marks still are.
    from types import SimpleNamespace as NS
    from app.queries.shared import _select_best_result_entry
    nt = (NS(result2=9999.0), 'meet')
    real = (NS(result2=43.21), 'meet')
    assert _select_best_result_entry([nt], 'Relay') is None
    assert _select_best_result_entry([nt, real], 'Relay') == real
    assert _select_best_result_entry([(NS(result2=0.0), 'm')], 'Field') is None


def test_hand_times_keep_their_h():
    # A hand time is shown as one ("23.5h"), not reformatted to 23.50, which
    # would read as a fully automatic time to the hundredth.
    from app.queries.formatting import _format_mark
    assert _format_mark(23.5, 'Track', '23.5h') == '23.5h'
    assert _format_mark(23.5, 'Track', '23.5 H') == '23.5h'
    assert _format_mark(23.5, 'Track', '23.50') == '23.50'
    assert _format_mark(70.0, 'Field', "5' 10\"") == "5'10\""


def test_leaderboard_ties_share_a_rank_unless_the_same_final_split_them():
    # Equal marks from different meets share a rank (1, 2, 2, 4); equal marks
    # from the same final keep that meet's order (in the jumps, misses).
    from types import SimpleNamespace as NS
    from app.queries.event_ranking import _rank_leaderboard

    def e(value, meet, place, kind='Final'):
        return {'result': NS(meet_id=meet, place=place, result_type=kind, result=None), 'result_value': value}

    ranks = [x['rank'] for x in _rank_leaderboard(
        [e(82.0, 1, 1), e(80.0, 2, 1), e(80.0, 3, 2), e(78.0, 4, 1)], 'Field')]
    assert ranks == [1, 2, 2, 4]
    # Same final, same height: the one placed 3rd (more misses) ranks behind.
    out = _rank_leaderboard([e(80.0, 7, 3), e(80.0, 7, 2), e(80.0, 9, 1)], 'Field')
    assert [(x['result'].place, x['rank']) for x in out] == [(2, 1), (1, 1), (3, 2)]
    assert out[0]['mark'] == "6'8\"" and out[0]['is_field']


def test_event_cutoffs_follow_the_advancement_rule(app):
    # The Cutoffs tile shows the last mark to advance for one season (the
    # official rule), not a range of 3rd-place marks across seasons.
    from app.queries.event_ranking import get_event_dashboard_analytics
    with app.app_context():
        ranges = get_event_dashboard_analytics('100 Meters', 'Girls', year=2024)['advancement_ranges']
    for target, cut in ranges.items():
        if cut:
            assert cut['year'] == 2024 and cut['count'] >= 1
