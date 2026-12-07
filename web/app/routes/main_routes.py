from datetime import datetime

import json
import os
import time
from urllib.parse import unquote

from flask import abort, redirect, render_template, request, url_for, Response, current_app
from . import main_bp
from ..queries import get_athletes
from ..queries.event_ranking import (
    get_event_dashboard_analytics,
    get_event_leaderboard,
)
from ..models import Athlete, School
from ..event_dashboards import EVENT_DASHBOARDS
from ..videos import INTERVIEW_VIDEOS
from ..services import cards, dashboard_v4
from common.const import CONST
from common.regional_hosts import get_configured_regional_hosts
from sqlalchemy.orm import joinedload

from ..analytics.regional_predictions import get_regional_predictions

# Master switch for the 2025 accuracy-check report. When False, the card on the
# /insights page is hidden and the URL returns a 404. Flip to False before
# pushing public; flip to True locally to spot-check the model.
SHOW_2025_REGIONAL_PREDICTIONS = True

@main_bp.route('/')
def home():
    return render_template('home.html')


@main_bp.route('/search')
def search_page():
    return render_template('athlete-search.html')


@main_bp.route('/events')
def events_page():
    selected_event = request.args.get('event', '')
    for page in EVENT_DASHBOARDS:
        if page['event'] == selected_event:
            requested_gender = request.args.get('gender', '').title()
            gender = (requested_gender if requested_gender in page['genders']
                      else page['genders'][0]).lower()
            return redirect(f"/events/{gender}/{page['slug']}")
    return render_template('events.html')


@main_bp.route('/insights')
def insights_page():
    return render_template(
        'insights/index.html',
        show_2025_regional_predictions=SHOW_2025_REGIONAL_PREDICTIONS,
    )


@main_bp.route('/insights/reports/percentiles-summary')
def percentiles_report_page():
    return render_template(
        'insights/report-viewer.html',
        title='Percentiles Summary Report',
        description='A comprehensive overview of track & field percentiles across all events, genders, and meet types.',
        pdf_url=url_for('static', filename='reports/percentiles_by10_readable.pdf'),
        download_name='TrackInsights_Percentiles_Summary.pdf',
    )


@main_bp.route('/insights/reports/top-returning-athletes')
def top_returning_athletes_report_page():
    return render_template(
        'insights/report-viewer.html',
        title='Top Returning Athletes Report',
        description='A summary of the top returning Indiana high school track and field athletes.',
        pdf_url=url_for('static', filename='reports/top_returning_athletes.pdf'),
        download_name='TrackInsights_Top_Returning_Athletes.pdf',
        show_credit_banner=True,
    )


@main_bp.route('/insights/percentiles')
def percentiles_query_page():
    return render_template('insights/percentiles.html')


@main_bp.route('/insights/sectional-trends')
def sectional_trends_page():
    return render_template('insights/sectional-trends.html')


@main_bp.route('/insights/hypothetical')
def hypothetical_query_page():
    return render_template('insights/hypothetical.html')


# Register the 2026 regional predictions report route
# The precomputed JSON the report pages read. Resolved from this file rather
# than from current_app.root_path: the deploy flattens web/ into the app root,
# so anything walking up from the package finds a directory that is not there.
# That exact mistake once sent both qualifier pages back to live computation.
def _static_data_path(subdir, filename):
    return os.path.join(os.path.dirname(__file__), '..', 'static', 'data', subdir, filename)


def _load_json(path, default):
    """Whatever is on disk, or `default` if the build has not produced it yet.

    A report page missing its data is a page that says so, not a 500 -- the
    precompute job runs between seasons and the site has to stand up in
    between.
    """
    try:
        with open(path, encoding='utf-8') as handle:
            return json.load(handle)
    except Exception:
        return default


def _updated_label():
    return '%s %d, %d' % (datetime.now().strftime('%B'), datetime.now().day,
                          datetime.now().year)


@main_bp.route('/insights/reports/2026-regional-predictions')
def regional_predictions_2026_report_page():
    year = 2026
    top_n = 10
    predictions_girls = _load_json(_static_data_path(
        'regional_predictions', f'regional_predictions_{year}_girls.json'), [])
    predictions_boys = _load_json(_static_data_path(
        'regional_predictions', f'regional_predictions_{year}_boys.json'), [])
    updated_label = _updated_label()

    girls_unavailable = not any(r.get('rows') for r in predictions_girls)
    boys_unavailable = not any(r.get('rows') for r in predictions_boys)

    return render_template(
        'insights/2026-regional-predictions.html',
        year=year,
        top_n=top_n,
        predictions_girls=predictions_girls,
        predictions_boys=predictions_boys,
        girls_unavailable=girls_unavailable,
        boys_unavailable=boys_unavailable,
        updated_label=updated_label,
    )


@main_bp.route('/insights/reports/2026-state-predictions')
def state_predictions_2026_report_page():
    year = 2026
    not_built = {"ready": False, "rows": [], "missing_regionals": [], "regionals_loaded": 0}
    girls = _load_json(_static_data_path(
        'state_predictions', f'state_predictions_{year}_girls.json'), dict(not_built))
    boys = _load_json(_static_data_path(
        'state_predictions', f'state_predictions_{year}_boys.json'), dict(not_built))
    updated_label = _updated_label()

    girls_unavailable = not girls.get('ready') or not girls.get('rows')
    boys_unavailable = not boys.get('ready') or not boys.get('rows')

    return render_template(
        'insights/2026-state-predictions.html',
        year=year,
        girls=girls,
        boys=boys,
        girls_unavailable=girls_unavailable,
        boys_unavailable=boys_unavailable,
        updated_label=updated_label,
    )


@main_bp.route('/insights/reports/2025-regional-predictions')
def regional_predictions_2025_report_page():
    if not SHOW_2025_REGIONAL_PREDICTIONS:
        from flask import abort
        abort(404)
    year = 2025
    top_n = 10
    sections = []
    for gender in ('Boys', 'Girls'):
        hosts = get_configured_regional_hosts(year, gender)
        predictions = get_regional_predictions(year, gender, top_n=top_n, hosts=hosts)
        sections.append({'gender': gender, 'predictions': predictions})
    return render_template(
        'insights/2025-regional-predictions.html',
        year=year,
        top_n=top_n,
        sections=sections,
    )


@main_bp.route('/insights/regional-qualifiers')
def regional_qualifiers_page():
    return render_template(
        'insights/regional-qualifiers.html',
        page_heading='Unofficial Regional Qualifiers',
        page_title='Unofficial Regional Qualifiers - Track Insights',
        page_description='Unofficial regional qualifier lists.',
        page_subtitle='These lists are unofficial and do not reflect any scratches that may have been made at the sectional level.',
        coverage_unit='sectionals',
        completed_field='completed_sectionals',
        total_field='total_sectionals',
        missing_field='missing_sectionals',
        load_error='Unable to load regional qualifiers.',
        detail_unavailable_text='That regional is awaiting meet result data.',
        api_status_url='/api/regional-qualifiers/status',
        api_detail_url='/api/regional-qualifiers',
    )


@main_bp.route('/insights/state-qualifiers')
def state_qualifiers_page():
    return render_template(
        'insights/state-qualifiers.html',
        page_heading='Unofficial State Qualifiers',
        page_title='Unofficial State Qualifiers - Track Insights',
        page_description='Unofficial state qualifier lists.',
        page_subtitle='These lists are unofficial and do not reflect any scratches that may have been made at the regional level.',
        coverage_unit='regional meet results',
        completed_field='completed_regionals',
        total_field='total_regionals',
        missing_field='missing_regionals',
        load_error='Unable to load state qualifiers.',
        status_error='Unable to load state status.',
        pending_text='State qualifiers are pending.',
        api_status_url='/api/state-qualifiers/status',
        api_detail_url='/api/state-qualifiers',
    )


@main_bp.route('/insights/hypothetical/result')
def hypothetical_result_detail():
    event = request.args.get('event', '')
    time = request.args.get('time', '')
    gender = request.args.get('gender', '')
    year = request.args.get('year', '')
    meet_type = request.args.get('meet_type', 'Sectional')
    enrollment = request.args.get('enrollment', '')
    grade_level = request.args.get('grade_level', '')
    return render_template(
        'insights/hypothetical-result-detail.html',
        event_name=event,
        time_input=time,
        gender=gender,
        year=year,
        meet_type=meet_type,
        enrollment=enrollment,
        grade_level=grade_level,
    )


@main_bp.route('/school-dashboard/<int:school_id>')
def school_dashboard(school_id):
    school = School.query.get(school_id)
    return render_template(
        'school-dashboard.html',
        school_id=school_id,
        school_name=school.school_name if school else None,
        school_city=school.city if school else None,
    )


@main_bp.route('/school-dashboard-v4/<int:school_id>')
@main_bp.route('/school-dashboard-v4/<int:school_id>/<gender>/<season>')
def school_dashboard_v4(school_id, gender=None, season=None):
    """The V4 dashboard: one indexed lookup, then render.

    No analysis happens here. Everything on the page was computed by
    app.jobs.precompute_dashboard_v4 and is read back whole.

    Gender and season are in the path rather than a query string so every view
    is a real URL -- linkable, bookmarkable, and cacheable by the browser.
    """
    timings = []

    def step(label, fn):
        started = time.perf_counter()
        try:
            return fn()
        finally:
            timings.append((label, (time.perf_counter() - started) * 1000))

    gender = gender or CONST.GENDER.BOYS
    payload = step('cache lookup',
                   lambda: dashboard_v4.load_payload(school_id, gender, season)
                   if season else None)

    if payload is None:
        # No season asked for, or none cached under that name: fall back to the
        # newest season this school has, so a bare URL always lands somewhere.
        available = step('season list',
                         lambda: dashboard_v4.season_choices(school_id, gender))
        if available:
            years = sorted([s for s in available if s.isdigit()], reverse=True)
            season = years[0] if years else available[0]
            payload = step('cache lookup',
                           lambda: dashboard_v4.load_payload(school_id, gender, season))

    # Nothing cached. In development, build it now rather than showing the
    # "not built yet" page: a fresh clone has no cache (it ships as a release
    # asset, not in git), and a teammate changing query code needs to see their
    # change rather than a payload that predates it. Never on the deployed site
    # -- see dashboard_v4.allow_live_build.
    built_live = False
    if payload is None and dashboard_v4.allow_live_build(current_app):
        payload = step('live build',
                       lambda: dashboard_v4.live_payload(school_id, gender, season))
        built_live = payload is not None

    if payload is None:
        school = School.query.get(school_id)
        return render_template(
            'school-dashboard-v4.html',
            payload=None,
            school_id=school_id,
            school_name=school.school_name if school else None,
            status=dashboard_v4.cache_status(),
            meta=dashboard_v4.cache_meta(),
            timings=timings,
            show_timings=_v4_show_timings(),
            built_live=False,
        ), (200 if school else 404)

    return render_template(
        'school-dashboard-v4.html',
        payload=payload,
        school_id=school_id,
        school_name=(payload.get('school') or {}).get('name'),
        # A live build is current by definition, so it must not inherit the
        # cache's staleness banner -- that banner would be describing a cache
        # this page did not read.
        status=None if built_live else dashboard_v4.cache_status(),
        meta=dashboard_v4.cache_meta(),
        timings=timings,
        show_timings=_v4_show_timings(),
        built_live=built_live,
    )


def _v4_show_timings():
    """Per-section timings, shown only when asked for.

    ?debug=timing in development, never by default -- the numbers are for
    answering "where did the time go", not for visitors.
    """
    if not request.args.get('debug') == 'timing':
        return False
    return bool(current_app.debug) or os.environ.get('TI_ALLOW_TIMING') == '1'


@main_bp.route('/interviews')
def interviews_page():
    return render_template('interviews.html', videos=INTERVIEW_VIDEOS)


@main_bp.route('/results')
def results_page():
    return render_template('results.html')


@main_bp.route('/athlete-dashboard/<int:athlete_id>')
def athlete_dashboard(athlete_id):
    athlete = Athlete.query.options(joinedload(Athlete.school)).get(athlete_id)
    athlete_id_key = str(athlete_id)
    athlete_videos = [
        video for video in INTERVIEW_VIDEOS
        if video.get('athlete_id') is not None and str(video.get('athlete_id')).strip() == athlete_id_key
    ]

    return render_template(
        'athlete-dashboard.html',
        athlete_id=athlete_id,
        athlete_name=f"{athlete.first} {athlete.last}" if athlete else None,
        school_name=athlete.school.school_name if athlete and athlete.school else None,
        athlete_videos=athlete_videos,
    )


def _card_design():
    theDesign = request.args.get('design', cards.theDefaultDesign).upper()
    if cards.is_design(theDesign) == False:
        abort(400, 'design must be E, B or A')
    return theDesign


def _card_or_404(athlete_id, meet_id, event_name):
    theCard = cards.get_card(athlete_id, meet_id, event_name)
    # WSGI hosts can leave percent escapes in the route parameter. Try the
    # exact event first, then decode once so hosted preview/image URLs work.
    if theCard is None:
        theDecodedEvent = unquote(event_name)
        if theDecodedEvent != event_name:
            theCard = cards.get_card(athlete_id, meet_id, theDecodedEvent)
    if theCard is None:
        abort(404)
    return theCard


def _card_image_response(theRender, theCard, theDesign, theDownloadName):
    try:
        theData = theRender(theCard, theDesign)
    except cards.CardRenderUnavailable as theError:
        current_app.logger.warning('card image unavailable: %s', theError)
        return Response('Card images are not available on this server yet.', status=503, mimetype='text/plain')
    except Exception:
        current_app.logger.exception('card image failed for %s', theCard['cardId'])
        return Response('The card image could not be rendered. Try again in a moment.', status=503, mimetype='text/plain')
    theResponse = Response(theData, mimetype='image/png')
    theResponse.headers['Cache-Control'] = 'public, max-age=86400'
    if request.args.get('download') == '1':
        theResponse.headers['Content-Disposition'] = 'attachment; filename="' + theDownloadName + '"'
    else:
        theResponse.headers['Content-Disposition'] = 'inline; filename="' + theDownloadName + '"'
    return theResponse


@main_bp.route('/card/<int:athlete_id>/<int:meet_id>/<path:event_name>.png')
def card_png(athlete_id, meet_id, event_name):
    theDesign = _card_design()
    theLayer = request.args.get('layer')
    if cards.is_layer(theDesign, theLayer) == False:
        abort(400, 'layer must be photo, on the Blackout design')
    theCard = _card_or_404(athlete_id, meet_id, event_name)
    theRender = cards.render_png
    theName = cards.download_name(theCard, theDesign)
    if theLayer is not None:
        theRender = lambda theCard, theDesign: cards.render_png(theCard, theDesign, theLayer)
        theName = 'layer-' + theName
    return _card_image_response(theRender, theCard, theDesign, theName)


@main_bp.route('/card/<int:athlete_id>/<int:meet_id>/<path:event_name>/sticker.png')
def card_sticker(athlete_id, meet_id, event_name):
    theDesign = _card_design()
    theCard = _card_or_404(athlete_id, meet_id, event_name)
    return _card_image_response(cards.render_sticker, theCard, theDesign, 'sticker-' + cards.download_name(theCard, theDesign))


@main_bp.route('/card-logo/<int:school_id>/chip.png')
def school_logo_chip(school_id):
    theData = cards.chip_logo_png(school_id)
    if theData is None:
        abort(404)
    theResponse = Response(theData, mimetype='image/png')
    theResponse.headers['Cache-Control'] = 'public, max-age=604800'
    return theResponse


@main_bp.route('/card-logo/<int:school_id>/white.png')
def school_logo_white(school_id):
    theData = cards.white_logo_png(school_id)
    if theData is None:
        abort(404)
    theResponse = Response(theData, mimetype='image/png')
    theResponse.headers['Cache-Control'] = 'public, max-age=604800'
    return theResponse


@main_bp.route('/card/<int:athlete_id>/<int:meet_id>/<path:event_name>/share')
def card_share_page(athlete_id, meet_id, event_name):
    theDesign = _card_design()
    theCard = _card_or_404(athlete_id, meet_id, event_name)
    theSummary = cards.card_summary(theCard)
    return render_template(
        'card-share.html',
        card=theCard,
        summary=theSummary,
        design=theDesign,
        other_designs=[(code, cards.design_name(code)) for code in cards.theDesignCodes if code != theDesign],
        design_name=cards.design_name(theDesign),
        png_url=url_for('main.card_png', athlete_id=athlete_id, meet_id=meet_id, event_name=theCard['event'], design=theDesign, _external=True),
        sticker_url=url_for('main.card_sticker', athlete_id=athlete_id, meet_id=meet_id, event_name=theCard['event'], design=theDesign, _external=True),
        share_url=theSummary['share_url'][theDesign],
        dashboard_url=url_for('main.athlete_dashboard', athlete_id=athlete_id, _external=True),
    )


@main_bp.route('/card/<int:athlete_id>/<int:meet_id>/<path:event_name>')
def card_page(athlete_id, meet_id, event_name):
    theDesign = _card_design()
    theCard = _card_or_404(athlete_id, meet_id, event_name)
    return Response(cards.card_html(theCard, theDesign), mimetype='text/html')


@main_bp.route('/athlete-dashboard/<int:athlete_id>/result/<int:meet_id>/<path:event_name>')
def athlete_result_detail(athlete_id, meet_id, event_name):
    result_type = request.args.get('result_type', 'Final')
    athlete = Athlete.query.options(joinedload(Athlete.school)).get(athlete_id)
    return render_template(
        'athlete-result-detail.html',
        athlete_id=athlete_id,
        meet_id=meet_id,
        event_name=event_name,
        result_type=result_type,
        athlete_name=f"{athlete.first} {athlete.last}" if athlete else None,
        school_name=athlete.school.school_name if athlete and athlete.school else None,
    )


@main_bp.route('/about')
def about():
    return redirect(url_for('main.home') + '#about', code=301)


@main_bp.route('/robots.txt')
def robots_txt():
    lines = [
        'User-agent: *',
        'Allow: /',
        '',
        f'Sitemap: {url_for("main.sitemap_xml", _external=True)}',
    ]
    return Response('\n'.join(lines), mimetype='text/plain')


@main_bp.route('/sitemap.xml')
def sitemap_xml():
    pages = [
        url_for('main.home', _external=True),
        url_for('main.search_page', _external=True),
        url_for('main.insights_page', _external=True),
        url_for('main.percentiles_report_page', _external=True),
        url_for('main.top_returning_athletes_report_page', _external=True),
        url_for('main.regional_predictions_2026_report_page', _external=True),
        url_for('main.percentiles_query_page', _external=True),
        url_for('main.sectional_trends_page', _external=True),
        url_for('main.hypothetical_query_page', _external=True),
        url_for('main.regional_qualifiers_page', _external=True),
        url_for('main.state_qualifiers_page', _external=True),
    ]
    pages.extend(
        f"{request.url_root.rstrip('/')}/events/{gender.lower()}/{page['slug']}"
        for page in EVENT_DASHBOARDS
        for gender in page['genders']
    )

    athletes = Athlete.query.with_entities(Athlete.athlete_id).all()
    for (aid,) in athletes:
        pages.append(url_for('main.athlete_dashboard', athlete_id=aid, _external=True))

    schools = School.query.with_entities(School.school_id).all()
    for (sid,) in schools:
        pages.append(url_for('main.school_dashboard', school_id=sid, _external=True))

    xml_entries = []
    for loc in pages:
        xml_entries.append(f'  <url><loc>{loc}</loc></url>')

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(xml_entries)
        + '\n</urlset>'
    )
    return Response(xml, mimetype='application/xml')


@main_bp.route('/events/<gender_slug>/<event_slug>')
def gender_event_dashboard(gender_slug, event_slug):
    if gender_slug not in ('boys', 'girls'):
        return 'Not Found', 404
    return event_dashboard(event_slug, fixed_gender=gender_slug.title())


@main_bp.route('/100m', defaults={"event_slug": "100m"}, endpoint="hundred_meter_leaderboard")
@main_bp.route('/200m', defaults={"event_slug": "200m"})
@main_bp.route('/400m', defaults={"event_slug": "400m"})
@main_bp.route('/800m', defaults={"event_slug": "800m"})
@main_bp.route('/1600m', defaults={"event_slug": "1600m"})
@main_bp.route('/3200m', defaults={"event_slug": "3200m"})
@main_bp.route('/100h', defaults={"event_slug": "100h"})
@main_bp.route('/110h', defaults={"event_slug": "110h"})
@main_bp.route('/300h', defaults={"event_slug": "300h"})
@main_bp.route('/4x100', defaults={"event_slug": "4x100"})
@main_bp.route('/4x400', defaults={"event_slug": "4x400"})
@main_bp.route('/4x800', defaults={"event_slug": "4x800"})
@main_bp.route('/shot-put', defaults={"event_slug": "shot-put"})
@main_bp.route('/discus', defaults={"event_slug": "discus"})
@main_bp.route('/pole-vault', defaults={"event_slug": "pole-vault"})
@main_bp.route('/high-jump', defaults={"event_slug": "high-jump"})
@main_bp.route('/long-jump', defaults={"event_slug": "long-jump"})
def event_dashboard(event_slug, fixed_gender=None):
    event_page = next(
        (page for page in EVENT_DASHBOARDS if page["slug"] == event_slug),
        None,
    )
    if event_page is None:
        return "Not Found", 404

    available_genders = event_page["genders"]
    if fixed_gender is not None and fixed_gender not in available_genders:
        return 'Not Found', 404
    gender = fixed_gender or request.args.get('gender', 'Boys')
    if gender not in available_genders:
        gender = available_genders[0]

    meet_type = request.args.get('meet_type', 'All')
    if meet_type not in ('All', *CONST.MEET_TYPE.ALL):
        meet_type = 'All'

    event_name = event_page["event"]
    selected_year = request.args.get('year', 'All')
    if selected_year != 'All':
        try:
            year = int(selected_year)
        except ValueError:
            year = None
            selected_year = 'All'
    else:
        year = None

    analytics = get_event_dashboard_analytics(
        event_name,
        gender,
        meet_type=None if meet_type == 'All' else meet_type,
        year=year,
    )
    years = sorted(analytics["years"], reverse=True)
    if year is not None and year not in years:
        year = None
        selected_year = 'All'
        analytics = get_event_dashboard_analytics(
            event_name,
            gender,
            meet_type=None if meet_type == 'All' else meet_type,
        )

    include_duplicates = request.args.get('include_duplicates') == 'true'
    results = get_event_leaderboard(
        event_name,
        gender,
        meet_type=None if meet_type == 'All' else meet_type,
        year=year,
        include_duplicates=include_duplicates,
    )
    return render_template(
        'event-dashboard.html',
        results=results,
        analytics=analytics,
        gender=gender,
        available_genders=available_genders,
        meet_type=meet_type,
        selected_year=selected_year,
        years=years,
        event_name=event_name,
        event_slug=event_slug,
        page_title=f"{gender} {event_page['label']}",
        is_relay=event_page.get("is_relay", False),
        include_duplicates=include_duplicates,
    )
   
