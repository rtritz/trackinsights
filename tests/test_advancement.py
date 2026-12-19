"""The official IHSAA advancement rule, in common/advancement.py."""
from common import advancement
from common.standards import get_state_standard


def test_field_sizes_and_open_spots():
    # 16 into each regional, from 4 sectionals x 3 automatic: 4 open spots.
    assert advancement.field_size("Sectional", 2024) == 16
    assert advancement.open_spots("Sectional", 2024) == 4
    # State: 8 regionals x 3 = 24 automatic; 27 through 2025 and 30 from 2026.
    assert advancement.field_size("Regional", 2025) == 27
    assert advancement.open_spots("Regional", 2025) == 3
    assert advancement.field_size("Regional", 2026) == 30
    assert advancement.open_spots("Regional", 2026) == 6
    assert advancement.field_size("State", 2026) is None
    assert advancement.open_spots("State", 2026) == 0


def test_fill_only_when_too_few_meet_the_standard():
    # 2026 State, 6 open spots, standard 10.90. Two meet it, so four more fill.
    marks = [10.80, 10.85, 10.95, 11.00, 11.05, 11.10, 11.20]
    assert advancement.rule_cut(marks, 6, 10.90, True) == (11.10, "fill")
    # Eight meet it: all eight advance and nobody else -- no fill.
    marks = [10.70, 10.72, 10.75, 10.78, 10.80, 10.82, 10.85, 10.88, 10.95]
    assert advancement.rule_cut(marks, 6, 10.90, True) == (10.90, "standard")


def test_pre_2026_state_fills_three_not_six():
    # Before 2026 only 3 spots open at State (27 - 24). With nobody at the
    # standard the third-best non-automatic mark is the line.
    marks = [11.00, 11.05, 11.10, 11.20, 11.30]
    assert advancement.rule_cut(marks, advancement.open_spots("Regional", 2024), 10.90, True) == (11.10, "fill")


def test_field_events_count_up_and_ties_at_the_line_advance():
    marks = [70, 72, 68, 68, 66]  # inches; higher is better
    cut = advancement.rule_cut(marks, 3, None, False)
    assert cut == (68, "fill")
    assert advancement.advances(68, cut, False)  # both 68s are in
    assert not advancement.advances(66, cut, False)


def test_a_pool_smaller_than_the_spots_sends_everyone():
    assert advancement.rule_cut([11.5], 4, None, True) is None
    assert advancement.advances(11.5, None, True)


def test_auto_places_and_hand_times():
    assert advancement.is_auto_place(1) and advancement.is_auto_place(3)
    assert not advancement.is_auto_place(0)  # a bad place in the data is not 1st-3rd
    assert not advancement.is_auto_place(4) and not advancement.is_auto_place(None)
    assert advancement.is_fat("10.85") and advancement.is_fat("1:52.34")
    assert not advancement.is_fat("23.5h") and not advancement.is_fat("10:13.0H")


def test_a_season_without_entered_standards_has_none():
    assert get_state_standard("Boys", "100 Meters", 2026) is not None
    assert get_state_standard("Boys", "100 Meters", 2027) is None
    assert get_state_standard("Boys", "100 Meters", 2022) is None


def test_a_tie_for_third_takes_a_fill_spot():
    # The field size is the total (IHSAA, as the unofficial lists publish it):
    # two athletes tied for 3rd at one sectional both advance automatically, so
    # a regional has 13 automatic qualifiers and only 3 fill spots, not 4.
    places = [("S21", 1), ("S21", 2), ("S21", 3), ("S21", 3),
              ("S22", 1), ("S22", 2), ("S22", 3),
              ("S23", 1), ("S23", 2), ("S23", 3),
              ("S24", 1), ("S24", 2), ("S24", 3), ("S24", 4)]
    extra = advancement.tied_auto_extra(places)
    assert extra == 1
    assert advancement.open_spots("Sectional", 2025, extra_autos=extra) == 3
    # No ties: the usual 4.
    assert advancement.tied_auto_extra([(m, p) for m in "ABCD" for p in (1, 2, 3, 5)]) == 0
    assert advancement.open_spots("Sectional", 2025, extra_autos=0) == 4


def test_no_open_spots_and_no_standard_lets_nobody_in():
    # A season whose standards are not entered yet (or a field the automatic
    # qualifiers already filled): nobody outside the top 3 advances.
    cut = advancement.rule_cut([10.9, 11.0, 11.1], 0, None, True)
    assert cut == (None, "closed")
    assert advancement.advances(10.5, cut, True) is False
    # With open spots but no standard, the fill still works.
    assert advancement.advances(10.9, advancement.rule_cut([10.9, 11.0, 11.1], 2, None, True), True) is True
