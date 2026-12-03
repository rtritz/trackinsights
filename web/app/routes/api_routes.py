import os
from flask import jsonify, render_template, request, current_app
from . import api_bp
from ..event_dashboards import EVENT_DASHBOARDS
from ..queries.event_ranking import get_event_dashboard_analytics, get_event_leaderboard
from ..services import cards
from ..queries import (
    get_athletes,
    get_athlete_by_id,
    add_athlete,
    search_bar,
    get_athlete_dashboard_data,
    get_athlete_result_rankings,
    get_percentile_options,
    get_percentiles_report,
    get_sectional_event_trends_options,
    get_sectional_event_trends,
    get_hypothetical_ranking_options,
    get_hypothetical_result_rankings,
    get_school_dashboard_data,
    _compute_school_percentiles,
    get_regional_qualifiers_status,
    get_regional_qualifiers,
    get_state_qualifiers_status,
    get_state_qualifiers,
)
from common.const import CONST


def _serve_precomputed(path):
    """Send a precomputed JSON file to the browser verbatim, or None if absent.

    The file IS the response -- these routes return the whole artifact, not a
    slice of it -- so parsing it into Python and re-serializing produced bytes
    almost identical to the ones already on disk, at 12ms per request for the
    largest of them against 0.5ms to read and send. The jobs write these files
    compact (app/jobs/artifacts.py) so the wire payload is no bigger for it.

    Returning None rather than raising lets the caller fall through to live
    computation, which is what happened before when the file was missing.

    The parse used to double as a corruption check. That job moved to where it
    is free: the jobs validate the payload as they serialize it and swap the
    file into place with os.replace, so a reader sees either the whole previous
    file or the whole new one -- never half of one.
    """
    try:
        with open(path, 'rb') as handle:
            data = handle.read()
    except OSError:
        return None
    if not data:
        return None
    return current_app.response_class(data, mimetype='application/json')


@api_bp.route('/athletes')
def api_get_athletes():
    athletes = get_athletes(50)
    return jsonify([{
        'id': a.athlete_id, 
        'first_name': a.first, 
        'last_name': a.last, 
        'school': a.school.school_name if a.school else None
    } for a in athletes])


@api_bp.route('/athletes/<int:aid>')
def api_get_athlete(aid):
    a = get_athlete_by_id(aid)
    if not a:
        return jsonify({'error': 'not found'}), 404
    return jsonify({
        'id': a.athlete_id, 
        'first_name': a.first, 
        'last_name': a.last,
        'graduation_year':a.graduation_year,
        'school': a.school.school_name if a.school else None
        
    })


@api_bp.route('/athletes', methods=['POST'])
def api_add_athlete():
    data = request.get_json() or {}
    fn = data.get('first_name')
    ln = data.get('last_name')
    if not fn or not ln:
        return jsonify({'error': 'first_name and last_name required'}), 400
    a = add_athlete(
        fn,
        ln,
        school=data.get('school'),
        gender=data.get('gender'),
        graduation_year=data.get('graduation_year'),
    )
    return jsonify({'id': a.athlete_id}), 201


@api_bp.route('/search')
def api_search_bar():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify([])
    results = search_bar(query)
    return jsonify(results)


@api_bp.route('/events/<event_slug>/distribution')
def api_event_distribution(event_slug):
    event_page = next((page for page in EVENT_DASHBOARDS if page['slug'] == event_slug), None)
    if event_page is None:
        return jsonify({'error': 'Event not found'}), 404

    gender = request.args.get('gender', event_page['genders'][0])
    meet_type = request.args.get('meet_type', 'All')
    selected_year = request.args.get('year', 'All')
    if gender not in event_page['genders'] or meet_type not in ('All', *CONST.MEET_TYPE.ALL):
        return jsonify({'error': 'Invalid distribution filters'}), 400
    try:
        year = None if selected_year == 'All' else int(selected_year)
    except ValueError:
        return jsonify({'error': 'Invalid season'}), 400

    analytics = get_event_dashboard_analytics(
        event_page['event'],
        gender,
        meet_type=None if meet_type == 'All' else meet_type,
        year=year,
    )
    if year is not None and year not in analytics['years']:
        return jsonify({'error': 'Invalid season'}), 400
    return jsonify({
        'distribution': analytics['distribution'],
        'percentiles': analytics['percentiles'],
        'eventType': analytics['event_type'],
        'lowerIsBetter': analytics['lower_is_better'],
        'distributionUsesMinutes': analytics['distribution_uses_minutes'],
    })


@api_bp.route('/events/<event_slug>/leaderboard')
def api_event_leaderboard(event_slug):
    event_page = next((page for page in EVENT_DASHBOARDS if page['slug'] == event_slug), None)
    if event_page is None:
        return jsonify({'error': 'Event not found'}), 404

    gender = request.args.get('gender', event_page['genders'][0])
    meet_type = request.args.get('meet_type', 'All')
    selected_year = request.args.get('year', 'All')
    if gender not in event_page['genders'] or meet_type not in ('All', *CONST.MEET_TYPE.ALL):
        return jsonify({'error': 'Invalid leaderboard filters'}), 400
    try:
        year = None if selected_year == 'All' else int(selected_year)
    except ValueError:
        return jsonify({'error': 'Invalid season'}), 400

    results = get_event_leaderboard(
        event_page['event'],
        gender,
        meet_type=None if meet_type == 'All' else meet_type,
        year=year,
        include_duplicates=request.args.get('include_duplicates') == 'true',
    )
    is_relay = event_page.get('is_relay', False)
    count = len(results)
    return jsonify({
        'html': render_template(
            'event-leaderboard-results.html',
            results=results,
            event_name=event_page['event'],
            is_relay=is_relay,
        ),
        'countLabel': f"{count} {'relay' if is_relay else 'mark'}{'s' if count != 1 else ''}",
    })


@api_bp.route('/athletes/<int:aid>/dashboard')
def api_get_athlete_dashboard(aid):
    data = get_athlete_dashboard_data(aid)
    if not data:
        return jsonify({'error': 'not found'}), 404
    return jsonify(data)


@api_bp.route('/athletes/<int:aid>/cards')
def api_get_athlete_cards(aid):
    if get_athlete_by_id(aid) is None:
        return jsonify({'error': 'not found'}), 404
    return jsonify({'cards': cards.list_cards(aid), 'problem': cards.public_paint_problem(current_app.config.get('CARDS_RENDER_PROBLEM'))})


@api_bp.route('/athletes/<int:aid>/result-rankings')
def api_get_result_rankings(aid):
    meet_id = request.args.get('meet_id', type=int)
    event = request.args.get('event')
    result_type = request.args.get('result_type', default='Final')

    if not meet_id or not event:
        return jsonify({'error': 'meet_id and event are required'}), 400

    data = get_athlete_result_rankings(aid, meet_id, event, result_type=result_type)
    if not data:
        return jsonify({'error': 'not found'}), 404

    return jsonify(data)


def _parse_multi_value(param_name, cast=str):
    values = request.args.getlist(param_name)
    if not values:
        raw_value = request.args.get(param_name)
        if raw_value:
            values = [raw_value]

    normalized = []
    for entry in values:
        if entry is None:
            continue
        for piece in str(entry).replace(';', ',').split(','):
            piece = piece.strip()
            if not piece:
                continue
            try:
                normalized.append(cast(piece))
            except ValueError as exc:
                raise ValueError(f"Invalid value '{piece}' for {param_name}") from exc

    return tuple(normalized) if normalized else None


@api_bp.route('/percentiles/options')
def api_percentile_options():
    data = get_percentile_options()
    return jsonify(data)


@api_bp.route('/percentiles')
def api_percentiles():
    try:
        filters = {
            'events': _parse_multi_value('events'),
            'genders': _parse_multi_value('genders'),
            'percentiles': _parse_multi_value('percentiles', int),
            'years': _parse_multi_value('years', int),
            'meet_types': _parse_multi_value('meet_types'),
            'grade_levels': _parse_multi_value('grade_levels', lambda value: value.upper()),
        }
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    try:
        payload = get_percentiles_report(**filters)
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 500

    return jsonify(payload)


@api_bp.route('/sectional-trends/options')
def api_sectional_trends_options():
    """Return filter options for sectional event trends."""
    try:
        data = get_sectional_event_trends_options()
        return jsonify(data)
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/sectional-trends')
def api_sectional_trends():
    """Return sectional event trends data for a given gender and event."""
    gender = request.args.get('gender', '').strip()
    event = request.args.get('event', '').strip()
    
    if not gender or not event:
        return jsonify({'error': 'gender and event are required'}), 400
    
    try:
        payload = get_sectional_event_trends(gender, event)
        return jsonify(payload)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/hypothetical-rank/options')
def api_hypothetical_rank_options():
    """Return filter options for the hypothetical athlete query."""
    try:
        data = get_hypothetical_ranking_options()
        return jsonify(data)
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/hypothetical-rank')
def api_hypothetical_rank():
    """Return ranking data for a hypothetical performance."""
    event = request.args.get('event', '').strip()
    time = request.args.get('time', '').strip()
    gender = request.args.get('gender', '').strip()
    year = request.args.get('year', type=int)
    meet_type = request.args.get('meet_type', 'Sectional').strip()
    enrollment = request.args.get('enrollment', type=int)
    grade_level = request.args.get('grade_level', '').strip() or None

    if not event or not time or not gender or not year:
        return jsonify({'error': 'event, time, gender, and year are required'}), 400

    try:
        data = get_hypothetical_result_rankings(
            event_name=event,
            performance_input=time,
            gender=gender,
            year=year,
            meet_type=meet_type,
            enrollment=enrollment,
            grade_level=grade_level,
        )
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500

    if not data:
        return jsonify({'error': 'No data found for the given parameters'}), 404

    return jsonify(data)


@api_bp.route('/schools/<int:school_id>/dashboard')
def api_get_school_dashboard(school_id):
    data = get_school_dashboard_data(school_id)
    if not data:
        return jsonify({'error': 'not found'}), 404
    return jsonify(data)


@api_bp.route('/schools/<int:school_id>/percentiles')
def api_get_school_percentiles(school_id):
    """Return school percentiles, optionally filtered to a single year."""
    year = request.args.get('year', type=int)
    results = _compute_school_percentiles(school_id, year=year)
    return jsonify(results)


@api_bp.route('/regional-qualifiers/status')
def api_regional_qualifiers_status():
    """Return regional readiness status for a gender and year."""
    gender = request.args.get('gender', 'Boys').strip()
    year = request.args.get('year', default=2026, type=int)
    if year is None or year < 2000:
        return jsonify({'error': 'year must be a valid season year'}), 400

    try:
        payload = get_regional_qualifiers_status(gender=gender, year=year)
        return jsonify(payload)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/regional-qualifiers')
def api_regional_qualifiers():
    """Return regional qualifier list for a specific gender, year, and regional."""
    gender = request.args.get('gender', 'Boys').strip()
    regional_num = request.args.get('regional_num', type=int)
    year = request.args.get('year', default=2026, type=int)

    if regional_num is None:
        return jsonify({'error': 'regional_num is required'}), 400
    if year is None or year < 2000:
        return jsonify({'error': 'year must be a valid season year'}), 400

    try:
        payload = get_regional_qualifiers(gender=gender, regional_num=regional_num, year=year)
        return jsonify(payload)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/state-qualifiers/status')
def api_state_qualifiers_status():
    """Return state readiness status for a gender and year."""
    gender = request.args.get('gender', 'Boys').strip()
    year = request.args.get('year', default=2026, type=int)
    if year is None or year < 2000:
        return jsonify({'error': 'year must be a valid season year'}), 400

    try:
        payload = get_state_qualifiers_status(gender=gender, year=year)
        return jsonify(payload)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/state-qualifiers')
def api_state_qualifiers():
    """Return state qualifier list for a specific gender and year, using precomputed JSON if available."""
    gender = request.args.get('gender', 'Boys').strip().title()
    year = request.args.get('year', default=2026, type=int)
    if year is None or year < 2000:
        return jsonify({'error': 'year must be a valid season year'}), 400
    if gender not in ("Boys", "Girls"):
        return jsonify({'error': 'gender must be Boys or Girls'}), 400

    # Prefer precomputed JSON for speed
    precomputed_path = os.path.join(
        current_app.root_path,
        'static', 'data', 'state_predictions',
        f'state_qualifiers_{year}_{gender.lower()}.json',
    )
    served = _serve_precomputed(precomputed_path)
    if served is not None:
        return served

    # Fallback to live computation if the file is missing
    try:
        payload = get_state_qualifiers(gender=gender, year=year)
        return jsonify(payload)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@api_bp.route('/regional-qualifiers/top-list')
def api_regional_top_list():
    """Return combined, sorted event lists across all regionals (1-8) for a given gender/year.

    For each event, qualifiers from all 8 regionals are merged and sorted best-to-worst
    using result2 (lower is better for track events, higher for field events).
    """
    gender = (request.args.get('gender', 'Boys') or '').strip().title()
    year = request.args.get('year', default=2026, type=int)
    source = (request.args.get('source', 'rankings') or '').strip().lower()
    if source not in ('rankings', 'results'):
        return jsonify({'error': "source must be 'rankings' or 'results'"}), 400
    if year is None or year < 2000:
        return jsonify({'error': 'year must be a valid season year'}), 400
    if gender not in ('Boys', 'Girls'):
        return jsonify({'error': 'gender must be Boys or Girls'}), 400

    # Prefer precomputed JSON (much faster on production where SQLite I/O is slow).
    # rankings -> combined_rankings_*.json (sectional-based projection snapshot)
    # results  -> combined_results_*.json  (regional-based actuals)
    # Generated by web/app/jobs/precompute_combined_rankings.py and
    # web/app/jobs/precompute_combined_results.py respectively.
    file_prefix = 'combined_rankings' if source == 'rankings' else 'combined_results'
    precomputed_path = os.path.join(
        current_app.root_path,
        'static', 'data', 'regional_predictions',
        f'{file_prefix}_{year}_{gender.lower()}.json',
    )
    served = _serve_precomputed(precomputed_path)
    if served is not None:
        return served

    # For source='results' we cannot fall back to the sectional-based live
    # computation (that would return projections, not actual regional results).
    # Return an empty payload so the UI shows "no data" instead of misleading data.
    if source == 'results':
        return jsonify({
            'context': {'gender': gender, 'year': year, 'source': 'results'},
            'events': [],
        })

    FIELD_EVENTS = {"High Jump", "Long Jump", "Triple Jump", "Shot Put", "Discus", "Pole Vault"}

    combined = {}
    event_meta = {}
    for regional_num in range(1, 9):
        try:
            payload = get_regional_qualifiers(gender=gender, regional_num=regional_num, year=year)
        except Exception:
            continue
        for event_block in payload.get('events', []):
            event_name = event_block.get('event')
            if not event_name:
                continue
            if event_name not in combined:
                combined[event_name] = []
                event_meta[event_name] = {
                    'event': event_name,
                    'event_type': event_block.get('event_type'),
                    'standard_mark': event_block.get('standard_mark'),
                }
            for row in event_block.get('qualifiers', []):
                if row.get('is_placeholder'):
                    continue
                enriched = dict(row)
                enriched['regional_num'] = regional_num
                combined[event_name].append(enriched)

    events_out = []
    for event_name, rows in combined.items():
        is_field = event_name in FIELD_EVENTS
        def sort_key(r, is_field=is_field):
            val = r.get('result2')
            if val is None:
                return float('-inf') if is_field else float('inf')
            return val
        sorted_rows = sorted(rows, key=sort_key, reverse=is_field)
        # De-duplicate: an athlete/school may appear multiple times across feeders; keep best result only
        seen = set()
        unique_rows = []
        for r in sorted_rows:
            key = (r.get('name') or r.get('school'), r.get('school'))
            if key in seen:
                continue
            seen.add(key)
            unique_rows.append(r)
        meta = event_meta[event_name]
        events_out.append({
            'event': event_name,
            'event_type': meta.get('event_type'),
            'standard_mark': meta.get('standard_mark'),
            'qualifiers': unique_rows,
        })

    return jsonify({
        'context': {'gender': gender, 'year': year},
        'events': events_out,
    })

# ---------------------------------------------------------------------------
# School dashboard (v4): the ranked lists behind a rank figure.
#
# Fetched only when a reader opens one, because they are large and shared -- the
# statewide table alone is 394 rows, identical for every school, so it is stored
# once per gender/season rather than embedded in each of the 414 payloads.
# ---------------------------------------------------------------------------
@api_bp.route('/v4/rankings/<gender>/<season>')
def api_v4_rankings(gender, season):
    from ..services import dashboard_v4
    event = (request.args.get('event') or '').strip()
    payload = dashboard_v4.load_rankings(gender, season, event)
    if payload is None:
        return jsonify({'error': 'not found'}), 404
    return jsonify(payload)
