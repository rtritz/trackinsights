"""The season write-up: each athlete named in full once, honors told per athlete."""

import html
import re

import pytest

from app.services.school_story import season_story


def _row(athlete_id, name, event, place, mark, prelim=False, placer=None, relay=False):
    return dict(athlete_id=None if relay else athlete_id, name='Relay' if relay else name, event=event,
                place=place, mark=mark, prelim=prelim, placer=placer, is_relay=relay, pr=False, pr_mark=None)


def _payload(lists, **counts):
    events = ['100 Meters', '200 Meters', '4 x 800 Relay', 'High Jump', 'Long Jump', 'Shot Put', 'Discus']
    summary = dict(qualifier_details=lists, pending=[],
                   sectional_team=dict(rank=7, total_teams=14, points=42.0), **counts)
    return dict(is_all_time=False, season='2026', gender='Girls', school=dict(name='Park Tudor'),
                summary=summary, events=[dict(name=e) for e in events],
                results=dict(rows=[dict(athlete_id=1, grade='JR'), dict(athlete_id=2, grade='JR')]))


def _text(markup):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', str(markup)))).strip()


@pytest.fixture()
def park_tudor():
    warner_s = _row(1, 'EMMA WARNER', 'High Jump', 1, "5'4\"")
    sorrell_sp = _row(2, 'Ella Sorrell', 'Shot Put', 2, "33'10\"")
    sorrell_dt = _row(2, 'Ella Sorrell', 'Discus', 2, "100'11\"")
    relay = _row(None, None, '4 x 800 Relay', 3, '10:01.00', relay=True)
    other = _row(3, 'Kylie Ritz', '200 Meters', 6, '28.00')
    lists = {
        'Sectional': [warner_s, sorrell_sp, sorrell_dt, relay, other],
        'Regional': [_row(1, 'EMMA WARNER', 'High Jump', 2, "5'4\""),
                     _row(2, 'Ella Sorrell', 'Shot Put', 9, "31'0\""),
                     _row(2, 'Ella Sorrell', 'Discus', 10, "95'0\""),
                     _row(None, None, '4 x 800 Relay', 11, '10:05.00', relay=True)],
        'State': [_row(1, 'EMMA WARNER', 'High Jump', 14, "5'2\"", placer=False)],
    }
    return _payload(lists, sectional_placer_athletes=3, sectional_placer_relays=1,
                    regional_qualifier_athletes=2, regional_qualifier_relays=1,
                    state_qualifier_athletes=1, state_qualifier_relays=0)


def test_athlete_named_in_full_once_then_by_last_name(app, park_tudor):
    with app.test_request_context():
        story = season_story(park_tudor)
    lede, more = _text(story['lede']), _text(story['more'])
    assert lede.startswith('Park Tudor girls placed 7th of 14 at Sectionals')
    assert 'Emma Warner (Jr.) in the high jump' in lede
    # Repeat mentions: last name, events not restated when unchanged.
    assert 'Warner went on to compete at State.' in lede
    assert (lede + more).count('Emma Warner') == 1
    # One sentence per athlete covering every round, events told together.
    assert more == ('Warner won the Sectional title in the high jump (5\'4") and was Regional runner-up (5\'4"). '
                    'Sorrell was Sectional runner-up in the shot put (33\'10") and discus (100\'11").')


def test_honors_merge_events_and_list_each_state_place(app):
    lists = {
        'Sectional': [_row(1, 'Emily Norris', '200 Meters', 1, '25.20'), _row(1, 'Emily Norris', 'Long Jump', 1, '17-2')],
        'Regional': [_row(1, 'Emily Norris', '200 Meters', 1, '25.00'), _row(1, 'Emily Norris', 'Long Jump', 1, '17-6')],
        'State': [_row(1, 'Emily Norris', '200 Meters', 6, '24.76', placer=True),
                  _row(1, 'Emily Norris', 'Long Jump', 5, '18-4', placer=True)],
    }
    payload = _payload(lists, sectional_placer_athletes=12, sectional_placer_relays=0,
                       regional_qualifier_athletes=10, regional_qualifier_relays=0,
                       state_qualifier_athletes=5, state_qualifier_relays=0, state_placers=2)
    with app.test_request_context():
        more = _text(season_story(payload)['more'])
    assert more == ('Emily Norris (Jr.) won Sectional and Regional titles in the 200m (25.20 and 25.00) and long jump (17-2 and 17-6), '
                    'and went on to place 5th in the long jump (18-4) and 6th in the 200m (24.76) at State.')


def test_rounds_told_in_order_and_prelim_places_are_not_honors(app):
    lists = {
        'Sectional': [_row(1, 'Alim Broadnax', 'Long Jump', 2, '22-5'), _row(2, 'Sam Swift', '100 Meters', 1, '12.0', prelim=True)],
        'Regional': [_row(1, 'Alim Broadnax', 'Long Jump', 1, '23-0')],
        'State': [_row(1, 'Alim Broadnax', 'Long Jump', 7, '23-1', placer=True)],
    }
    payload = _payload(lists, sectional_placer_athletes=2, regional_qualifier_athletes=1, state_qualifier_athletes=1,
                       state_placers=1)
    with app.test_request_context():
        story = season_story(payload)
    more = _text(story['more'])
    # Already introduced in the lede, so the honors use his last name.
    assert 'Alim Broadnax (Jr.)' in _text(story['lede'])
    assert more == ('Broadnax was Sectional runner-up in the long jump (22-5) and won the Regional title (23-0), '
                    'and went on to place 7th at State (23-1).')
    assert 'Swift' not in more


def test_pending_and_all_time(app, park_tudor):
    park_tudor['summary']['pending'] = ['Sectional', 'Regional', 'State']
    with app.test_request_context():
        assert _text(season_story(park_tudor)['lede']) == '2026 playoff results are pending.'
        assert season_story(dict(park_tudor, is_all_time=True)) is None


def test_team_titles_are_told_once(app):
    """A team that wins every round reads "won Sectional, Regional, and State
    titles" -- not "won Sectionals. The team won its Regional and won the State
    title." A runner-up finish joins the same sentence."""
    payload = _payload({'Sectional': [_row(1, 'Emily Norris', '200 Meters', 1, '25.20')]},
                       sectional_placer_athletes=1)
    payload['summary'].update(sectional_team=dict(rank=1, total_teams=11, points=156.0),
                              regional_team=dict(rank=1), state_team=dict(rank=1))
    with app.test_request_context():
        lede = _text(season_story(payload)['lede'])
    assert lede.startswith('Park Tudor girls won Sectional, Regional, and State titles')
    assert 'The team' not in lede
    payload['summary'].update(regional_team=dict(rank=2), state_team=dict(rank=5))
    with app.test_request_context():
        lede = _text(season_story(payload)['lede'])
    assert lede.startswith('Park Tudor girls won Sectionals and finished Regional runner-up')
