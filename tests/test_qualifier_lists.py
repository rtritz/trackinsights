"""The live qualifier lists: the official IHSAA rule on a full-size pool.

A season (2027) with no 3 Participant Standard entered, four sectionals feeding
Regional 1, six finalists each: 12 automatic qualifiers (the top 3 of each) and
4 open spots for the best of the rest -- 16 into the regional.
"""
import pytest

from app import db
from app.models import Athlete, AthleteResult, Meet
from app.queries.qualifiers import _compute_event_qualifiers
from common import advancement

YEAR = 2027
EVENT = '100 Meters'


@pytest.fixture()
def pool(app):
    with app.app_context():
        meets, athletes, results = [], [], []
        athlete_id = 7000
        for num in (1, 2, 3, 4):
            meet_id = 700 + num
            meets.append(Meet(meet_id=meet_id, host=f'Host {num}', meet_type='Sectional',
                              meet_num=num, gender='Boys', year=YEAR))
            for place in range(1, 7):
                athlete_id += 1
                # Marks get slower down each final and across sectionals, so the
                # best non-automatic marks are the 4th places: 11.04, 11.14, ...
                mark = round(10.70 + place * 0.06 + num * 0.10, 2)
                athletes.append(Athlete(athlete_id=athlete_id, first='P', last=str(athlete_id),
                                        school_id=1, gender='Boys', graduation_year=2028))
                results.append(AthleteResult(athlete_id=athlete_id, meet_id=meet_id, event=EVENT,
                                             result_type='Final', result=f'{mark:.2f}', result2=mark,
                                             place=place, grade='SR'))
        db.session.add_all(meets + athletes + results)
        db.session.commit()
        yield
        db.session.rollback()


def qualifiers(app):
    with app.app_context():
        return _compute_event_qualifiers(EVENT, 'Boys', YEAR, (1, 2, 3, 4), 'Sectional',
                                         advancement.REGIONAL_FIELD_SIZE)


def test_top_three_of_each_sectional_plus_four_fill_make_sixteen(app, pool):
    rows = qualifiers(app)
    kinds = [r['qualifier_type'] for r in rows]
    assert kinds.count('auto') == 12
    assert kinds.count('fill') == 4
    assert len(rows) == 16
    # The fill goes to the best non-automatic marks, from any of the four sectionals.
    fill = sorted(r['result2'] for r in rows if r['qualifier_type'] == 'fill')
    non_auto = sorted(r.result2 for r in AthleteResult.query.filter(
        AthleteResult.meet_id.between(701, 704), AthleteResult.place > 3).all())
    with app.app_context():
        assert fill == non_auto[:4]


def test_a_hand_time_cannot_take_a_fill_spot(app, pool):
    with app.app_context():
        # The fastest non-automatic mark, but hand-timed.
        row = AthleteResult.query.filter_by(meet_id=701, place=4).one()
        row.result, row.result2 = '10.50h', 10.50
        db.session.commit()
    rows = qualifiers(app)
    assert not any(r['result'] == '10.50h' for r in rows)
    assert sum(1 for r in rows if r['qualifier_type'] == 'fill') == 4


def test_a_tie_at_the_last_fill_spot_takes_everyone_tied(app, pool):
    with app.app_context():
        fill = sorted(AthleteResult.query.filter(AthleteResult.meet_id.between(701, 704),
                                                 AthleteResult.place > 3).all(), key=lambda r: r.result2)
        line = fill[3].result2
        fill[4].result2, fill[4].result = line, f'{line:.2f}'
        db.session.commit()
    rows = qualifiers(app)
    assert sum(1 for r in rows if r['qualifier_type'] == 'fill') == 5


def test_a_place_of_zero_is_not_an_automatic_qualifier(app, pool):
    with app.app_context():
        row = AthleteResult.query.filter_by(meet_id=701, place=6).one()
        row.place = 0
        db.session.commit()
    rows = qualifiers(app)
    assert not any(r['qualifier_type'] == 'auto' and r['place'] == 0 for r in rows)
