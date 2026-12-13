"""The prediction reports: projected team scores from the meets that feed a round."""
from app import db
from app.analytics.regional_predictions import get_regional_predictions
from app.models import Athlete, AthleteResult, Meet
from common import scoring

YEAR = 2027


def seed_regional_one(marks):
    """Regional 1's four feeder sectionals, with one 100m entrant per mark.

    marks: [(school_id, sectional_num, mark), ...]
    """
    for num in (1, 2, 3, 4):
        db.session.add(Meet(meet_id=800 + num, host=f'S{num}', meet_type='Sectional',
                            meet_num=num, gender='Boys', year=YEAR))
    for i, (school_id, num, mark) in enumerate(marks):
        athlete_id = 8000 + i
        db.session.add(Athlete(athlete_id=athlete_id, first='P', last=str(i), school_id=school_id,
                               gender='Boys', graduation_year=2028))
        db.session.add(AthleteResult(athlete_id=athlete_id, meet_id=800 + num, event='100 Meters',
                                     result_type='Final', result=str(mark), result2=mark, place=1, grade='SR'))
    db.session.commit()


def test_a_regional_is_scored_by_mark_with_ties_split(app):
    with app.app_context():
        seed_regional_one([
            (1, 1, 10.50),   # Alpha: best mark -> 10
            (2, 2, 10.60),   # Beta and Gamma tie for 2nd -> (8 + 6) / 2 = 7 each
            (3, 3, 10.60),
            (2, 4, 9999.0),  # an NT scores nothing
        ])
        regionals = get_regional_predictions(YEAR, 'Boys', top_n=None)
    assert [r['regional_num'] for r in regionals] == [1]
    rows = {r['team']: r for r in regionals[0]['rows']}
    assert rows['Alpha High']['score'] == 10 and rows['Alpha High']['place'] == 1
    assert rows['Beta High']['score'] == rows['Gamma High']['score'] == 7
    assert rows['Beta High']['place'] == rows['Gamma High']['place'] == 2


def test_a_regional_with_a_feeder_missing_is_not_projected(app):
    with app.app_context():
        for num in (1, 2, 3):  # sectional 4 has no results yet
            db.session.add(Meet(meet_id=810 + num, host='S', meet_type='Sectional',
                                meet_num=num, gender='Boys', year=YEAR))
            db.session.add(AthleteResult(athlete_id=101, meet_id=810 + num, event='100 Meters',
                                         result_type='Final', result='11.0', result2=11.0, place=1))
        db.session.commit()
        assert get_regional_predictions(YEAR, 'Boys', top_n=None) == []


def test_scoring_by_mark_uses_the_shared_table():
    # Field events: higher is better; three tied at the top share 10 + 8 + 6.
    points = scoring.points_by_mark(scoring.PLACE_POINTS, [('a', 72), ('b', 72), ('c', 72), ('d', 70)], False)
    assert points == {'a': 8, 'b': 8, 'c': 8, 'd': 5}
    # State scores nine places, 3rd worth 7.
    points = scoring.points_by_mark(scoring.STATE_PLACE_POINTS, [(n, 10 + n) for n in range(10)], True)
    assert points[2] == 7 and points[8] == 1 and 9 not in points
