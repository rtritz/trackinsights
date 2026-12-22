"""Turning stored values into the strings a page prints.

A mark is stored twice -- `result` as it was recorded, `result2` as a float for
sorting -- and a page needs a third form: the one a reader expects to see, with
the right units, the right precision, and a sensible fallback when the value is
one of the non-numeric sentinels the scraping pipeline writes.

These are pure functions of their arguments. They are the bottom of the
package's dependency order: everything may call them, they call nothing here.
"""
from common.const import CONST


def _ordinal(value: int) -> str:
    if 10 <= value % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def _clock(seconds) -> str:
    """Seconds as 10.85 or 1:52.34, rounded to the hundredth *before* the
    minutes are split off, so 119.996 is 2:00.00 and never 1:60.00."""
    hundredths = int(round(seconds * 100))
    if hundredths >= 6000:
        minutes, rest = divmod(hundredths, 6000)
        return f"{minutes}:{rest // 100:02d}.{rest % 100:02d}"
    return f"{hundredths / 100:.2f}"


def _format_sectional_name(host, meet_num):
    if host and meet_num:
        return f"{host} (Meet {meet_num})"
    if host:
        return host
    if meet_num:
        return f"Meet {meet_num}"
    return "Unknown Sectional"


def _format_place_label(value):
    numeric = _safe_int(value)
    if numeric is None:
        return value
    return _ordinal(numeric)


def _format_sectional_result(value, event_type: str) -> str:
    """A mark for display; "" when there is none. The same format as
    _format_result_display (one mark format across the site -- and the same
    as TI.formatMark in static/js/ti-utils.js)."""
    if value is None:
        return ""
    return _format_result_display(value, event_type)


def _format_mark(raw_value, event_type, result_text):
    """A mark for display, keeping a hand time a hand time: "23.5h" stays
    "23.5h" (reformatting its value would print 23.50, which reads as a
    fully automatic time to the hundredth). Everything else is formatted
    from the numeric value, as _format_result_display."""
    text = str(result_text or '').strip()
    if event_type != "Field" and text.lower().endswith('h'):
        return text[:-1].strip() + 'h'
    return _format_result_display(raw_value, event_type)


def _format_result_display(raw_value, event_type):
    """Format a raw numeric result for display."""
    if raw_value is None:
        return "—"
    if event_type == "Field":
        # Feet-inches with a dash, quarter inches at most, no trailing zeros:
        # 20-0.5, 23-1, 44-4.25 (the stored result text uses the same format).
        total_inches = round(raw_value, 2)
        feet = int(total_inches // 12)
        inches = round(total_inches - 12 * feet, 2)
        if inches >= 12:
            feet, inches = feet + 1, inches - 12
        text = f"{inches:.2f}".rstrip('0').rstrip('.')
        return f"{feet}-{text}"
    return _clock(raw_value)


def _format_gap_display(raw_value, event_type):
    """Format a *difference* between two marks.

    A field gap under a foot is inches alone ("4.5\"") -- what a coach thinks in
    at that range. A foot or more is feet and inches with the unit marks
    ("2' 5.25\""), not the dash format of a mark: "1-3" short of a cut reads as
    a score, and "-1-3" as nothing at all.
    """
    if raw_value is None:
        return None
    if event_type == CONST.EVENT_TYPE.FIELD and raw_value < 12:
        if raw_value == int(raw_value):
            return f'{int(raw_value)}"'
        return f'{raw_value:.2f}"'.replace('.00"', '"')
    if event_type == CONST.EVENT_TYPE.FIELD:
        feet, inches = _format_result_display(raw_value, event_type).split('-')
        return f"{feet}' {inches}\""
    display = _format_result_display(raw_value, event_type)
    # A running gap is a number of seconds and has to say so -- "0.29" on its own
    # reads as a placing or a wind reading. A gap long enough to be formatted with
    # a colon is already minutes and seconds, so it carries its own units.
    if display and ":" not in display:
        return f"{display}s"
    return display


def _safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
