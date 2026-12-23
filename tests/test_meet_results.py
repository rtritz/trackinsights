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


def test_results_opens_on_the_seasons_champions(client):
    # /meets with no meet: the latest season's champions -- both State podiums,
    # then each gender's Regional and Sectional champions. Gender and meet stay
    # unchosen; full results are picked from the MEET box.
    page = client.get('/meets').get_data(as_text=True)
    assert 'id="year-seg"' in page and 'id="meet-button"' in page
    assert 'id="gender-seg"' not in page                               # no header Gender control...
    assert 'id="pop-gender"' in page and 'id="meet-search"' in page   # ...it's in the popover, with Find your school
    assert '2024 Season Recap' in page and 'id="meet-button-text" class="truncate">Choose a meet<' in page
    assert 'Girls State' in page and 'data-open-meet="state" data-gender="Girls"' in page
    assert 'data-open-champs="champs-girls"' in page and '<dialog id="champs-girls"' in page   # champions in a pop-up
    assert 'data-open-meet="sectional-1" data-gender="Girls"' in page and 'Alpha High' in page   # S1's champion
    assert 'id="results"' not in page                                   # no meet's results yet


def test_the_landing_keeps_both_genders(client):
    # A chosen gender only narrows the MEET box: both State cards stay.
    page = client.get('/meets?gender=girls').get_data(as_text=True)
    assert '2024 Season Recap' in page and 'Boys State' in page and 'Girls State' in page
    data = client.get('/api/meets/view').get_json()
    assert data['mode'] == 'season' and data['gender'] is None and data['meet'] is None


def test_state_has_no_path_or_stepping(client):
    page = client.get('/meets?year=2024&gender=boys&meet=state').get_data(as_text=True)
    assert '2024 Boys State Meet' in page and 'id="meet-button-text" class="truncate">Boys · State Meet<' in page
    assert 'See girls results' not in page                              # switching gender: the MEET popover
    assert 'aria-label="Playoff path' not in page and 'aria-label="Next: ' not in page


def test_a_meet_loads_its_results(client):
    page = client.get('/meets?year=2024&gender=girls&meet=sectional-1').get_data(as_text=True)
    assert '2024 Girls Sectional 1' in page and 'Alpha High' in page
    assert '>Girls · Sectional: 1 - Alpha Sectional<' in page
    assert 'id="meet-card"' in page and page.index('id="meet-heading"') > page.index('id="meet-card"')   # title inside the meet card
    # The shortcut line: its Regional's feeders, the Regional, State; this meet marked.
    assert 'aria-label="Playoff path' in page and 'data-meet-link="regional-1"' in page
    assert 'title="Sectional 1 - Alpha Sectional" aria-current="page">Sectional 1<' in page   # this meet: marked, not a link
    assert 'data-meet-link="sectional-1"' not in page
    assert 'id="event-tracks"' in page and 'class="mr-feed"' not in page   # a Sectional has no feeder column


def test_regional_results_show_each_athletes_feeder_sectional(client):
    page = client.get('/meets?year=2024&gender=boys&meet=regional-1').get_data(as_text=True)
    assert 'Feeder Sectional' in page and 'data-feeder="sectional-1"' in page
    # The pill names the host; the number is only in its title.
    assert 'title="Sectional 1 - Alpha Sectional" aria-label="Open Sectional 1 - Alpha Sectional">Alpha Sectional</button>' in page


def test_an_unposted_meet_falls_back_to_the_latest_posted(client):
    page = client.get('/meets?year=2024&gender=girls&meet=regional-9').get_data(as_text=True)
    assert '2024 Girls State Meet' in page and '>Girls · State Meet<' in page
    assert client.get('/meets?year=1999').status_code == 200   # an unknown season: the latest one


def test_view_api_reports_what_it_showed(client):
    data = client.get('/api/meets/view?year=2024&gender=girls&meet=sectional-1').get_json()
    assert data['mode'] == 'meet' and 'Alpha High' in data['html'] and data['meet'] == 'sectional-1'
    data = client.get('/api/meets/view?year=2024&gender=girls&meet=sectional-9').get_json()
    assert data['meet'] == 'state' and data['gender'] == 'Girls'


def test_meet_menu_lists_the_tournament_with_each_meets_schools(client):
    data = client.get('/api/meets/2024/menu').get_json()
    girls = data['genders']['Girls']
    assert girls['state']['key'] == 'state' and girls['state']['posted']
    regional = next(r for r in girls['regionals'] if r['key'] == 'regional-1')
    sectional = regional['sectionals'][0]
    assert sectional['key'] == 'sectional-1' and sectional['num'] == 1 and sectional['host'] == 'Alpha Sectional'
    assert 'Alpha High' in [data['schools'][i][1] for i in sectional['schools']]
    assert client.get('/api/meets/1999/menu').status_code == 404


def test_default_meet_prefers_state_then_highest_regional():
    from unittest.mock import patch
    from app.queries import meet_results as mr
    with patch.object(mr, '_posted', return_value={'state': False, 'regional-1': True, 'regional-3': True,
                                                   'regional-8': False, 'sectional-2': True}):
        assert mr.default_meet_key(2024, 'Boys') == 'regional-3'
    with patch.object(mr, '_posted', return_value={'state': False, 'sectional-4': True, 'sectional-2': True}):
        assert mr.default_meet_key(2024, 'Boys') == 'sectional-2'
    with patch.object(mr, '_posted', return_value={'state': True, 'regional-1': True}):
        assert mr.default_meet_key(2024, 'Boys') == 'state'


def test_shortcut_line_steps_through_its_level_and_wraps():
    from unittest.mock import patch
    from app.queries import meet_results as mr
    m = lambda t, n, posted=True: dict(key=f"{t.lower()}-{n}", type=t, num=n, host=f"H{n}", posted=posted, schools=[])
    regs = [dict(m('Regional', 1), sectionals=[m('Sectional', 1), m('Sectional', 2)]),
            dict(m('Regional', 2), sectionals=[m('Sectional', 3, posted=False), m('Sectional', 4)])]
    menu = dict(genders={'Boys': dict(state=dict(key='state', type='State', num=1, host=None, posted=True, schools=[]),
                                      regionals=regs, other=[])})
    with patch.object(mr, 'meets_menu', return_value=menu):
        last = mr._meet_path(2026, 'Boys', 'regional-2')
        assert (last['prev']['key'], last['next']['key']) == ('regional-1', 'regional-1')   # wraps
        s4 = mr._meet_path(2026, 'Boys', 'sectional-4')
        assert (s4['prev']['key'], s4['next']['key']) == ('sectional-2', 'sectional-1')    # skips unposted S3
        assert mr._meet_path(2026, 'Boys', 'state') is None
        assert [x['text'] for x in s4['steps']] == ['Sectional 4', 'Regional 2', 'State']
        assert [x['text'] for x in last['steps']] == ['Regional 2', 'State']


def test_old_results_addresses_redirect(client):
    cases = {
        '/meets?season=2024&gender=girls': '/meets?year=2024&gender=girls',
        '/meets/2024': '/meets?year=2024',
        '/meets/2024/girls': '/meets?year=2024&gender=girls',
        '/meets/2024/girls/sectional/1': '/meets?year=2024&gender=girls&meet=sectional-1',
        '/meets/2024/boys/state/1': '/meets?year=2024&gender=boys&meet=state',
    }
    for old, new in cases.items():
        r = client.get(old)
        assert r.status_code == 301 and r.headers['Location'].endswith(new), old
    assert client.get('/meets/2024/coed').status_code == 404
    assert client.get('/meets/2024/girls/district/1').status_code == 404


def test_meet_keys_round_trip():
    from app.queries.meet_results import meet_key, parse_meet_key
    assert parse_meet_key('state') == ('State', 1)
    assert parse_meet_key('Regional-2') == ('Regional', 2)
    assert parse_meet_key('sectional-0') is None and parse_meet_key('district-1') is None
    assert meet_key(dict(meet_type='Sectional', meet_num=14)) == 'sectional-14'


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
    assert _format_mark(70.0, 'Field', "5' 10\"") == "5-10"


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
    assert out[0]['mark'] == "6-8" and out[0]['is_field']


def test_event_cutoffs_follow_the_advancement_rule(app):
    # The Cutoffs tile shows the last mark to advance for one season (the
    # official rule), not a range of 3rd-place marks across seasons.
    from app.queries.event_ranking import get_event_dashboard_analytics
    with app.app_context():
        ranges = get_event_dashboard_analytics('100 Meters', 'Girls', year=2024)['advancement_ranges']
    for target, cut in ranges.items():
        if cut:
            assert cut['year'] == 2024 and cut['count'] >= 1
