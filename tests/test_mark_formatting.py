"""Marks print the same way everywhere, and rounding never carries into 60
seconds or 12 inches."""
from app.analytics.percentile_tables import convert_back
from app.queries.formatting import _format_result_display, _format_sectional_result


def test_times_round_before_the_minutes_split():
    for formatter in (_format_result_display, _format_sectional_result):
        assert formatter(119.996, "Track") == "2:00.00"
        assert formatter(59.999, "Track") == "1:00.00"
        assert formatter(112.34, "Track") == "1:52.34"
        assert formatter(10.854, "Track") == "10.85"
    assert convert_back("Track", 119.996) == "2:00.00"
    assert convert_back("Track", 65.5) == "1:05.50"
    assert convert_back("Track", 10.854) == "10.85"


def test_distances_round_before_the_feet_split():
    assert _format_result_display(287.999, "Field") == "24'0\""
    assert _format_sectional_result(287.999, "Field") == "24'0\""
    assert _format_result_display(276.5, "Field") == "23'0.5\""
    assert convert_back("Field", 287.999) == "24' 0\""
    assert convert_back("Field", 71.25) == "5' 11.25\""
