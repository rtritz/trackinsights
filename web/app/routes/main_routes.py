from datetime import datetime
from functools import lru_cache

from urllib.parse import unquote

from flask import abort, redirect, render_template, request, url_for, Response, current_app
from . import main_bp
from ..queries import current_season
from ..queries.event_ranking import (
    get_event_dashboard_analytics,
    get_event_leaderboard,
)
from .. import db
from ..models import Athlete, School
from ..queries.cache import _db_fingerprint
from ..event_dashboards import EVENT_DASHBOARDS
from ..videos import INTERVIEW_VIDEOS
from ..services import cards
from common import cache_db
from common.const import CONST
from common.regional_hosts import get_configured_regional_hosts
from sqlalchemy import text as sqlalchemy_text
from sqlalchemy.orm import joinedload

from ..analytics.regional_predictions import get_regional_predictions

# Master switch for the 2025 accuracy-check report. When False, it is left off
# /directory and the URL returns a 404. Keep it False in the repo (the site is
# public); flip to True locally to spot-check the model.
SHOW_2025_REGIONAL_PREDICTIONS = False

@main_bp.route('/')
def home():
    return render_template('home.html', site_stats=_site_stats(_db_fingerprint()))


def _rounded_down(n):
    """25,764 -> '25,700+': the About stats' style, three significant figures."""
    if n < 1000:
        return '{:,}'.format(n)
    step = 10 ** (len(str(n)) - 3)
    return '{:,}+'.format(n // step * step)


@lru_cache(maxsize=1)
def _site_stats(_fingerprint):
    """The About section's numbers, counted from Track.db (cached until it
    changes): athletes and schools with at least one result, every individual
    and relay result in any round, and every meet."""
    def count(sql):
        return db.session.execute(sqlalchemy_text(sql)).scalar() or 0
    athletes = count('select count(distinct athlete_id) from athlete_result')
    results = count('select count(*) from athlete_result') + count('select count(*) from relay_result')
    schools = count('select count(distinct school_id) from ('
                    'select a.school_id from athlete_result ar join athlete a on a.athlete_id = ar.athlete_id '
                    'union select school_id from relay_result)')
    meets = count('select count(*) from meet where meet_id in '
                  '(select meet_id from athlete_result union select meet_id from relay_result)')
    return dict(athletes=_rounded_down(athletes), results=_rounded_down(results),
                schools='{:,}'.format(schools), meets='{:,}'.format(meets))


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


@main_bp.route('/directory')
def directory_page():
    """Every page reachable without a search, as grouped lists. Not linked
    from anywhere and not in the sitemap: you type the URL."""
    reports = [
        ('2026 Regional Predictions', url_for('main.regional_predictions_2026_report_page')),
        ('2026 State Predictions', url_for('main.state_predictions_2026_report_page')),
    ]
    if SHOW_2025_REGIONAL_PREDICTIONS:
        reports.append(('2025 Regional Predictions', url_for('main.regional_predictions_2025_report_page')))
    groups = [
        ('Results', [
            ('Meet Results', url_for('main.meets_page')),
            ('Search athletes, schools and events', url_for('main.search_page')),
        ]),
        ('Qualifiers', [
            ('Unofficial Regional Qualifiers', url_for('main.regional_qualifiers_page')),
            ('Unofficial State Qualifiers', url_for('main.state_qualifiers_page')),
        ]),
        ('Analysis', [
            ('Percentiles', url_for('main.percentiles_query_page')),
        ]),
        ('Reports', reports),
        ('More', [
            ('Home', url_for('main.home')),
            ('Interviews', url_for('main.interviews_page')),
            ('About', url_for('main.home') + '#about'),
        ]),
    ]
    return render_template('directory.html', groups=groups, events=EVENT_DASHBOARDS)



@main_bp.route('/insights/percentiles')
def percentiles_query_page():
    return render_template('insights/percentiles.html')


# The report pages read their data from dashboard_cache.db (common/cache_db.py),
# built by build_all. A report whose data has not been built shows its "not
# available" state rather than an error.
def _updated_label(*names):
    """When the report's data was built ("December 7, 2026"), from the newest
    build stamp among its artifacts -- not today's date, which made every
    report claim it was updated today. None when nothing has been built."""
    stamps = cache_db.artifact_stamps()
    built = [stamps[name][3] for name in names if name in stamps and stamps[name][3]]
    if not built:
        return None
    try:
        when = datetime.fromisoformat(max(built))
    except ValueError:
        return None
    return '%s %d, %d' % (when.strftime('%B'), when.day, when.year)


@main_bp.route('/insights/reports/2026-regional-predictions')
def regional_predictions_2026_report_page():
    year = 2026
    top_n = 10
    predictions_girls = cache_db.load_artifact(f'regional_predictions_{year}_girls', [])
    predictions_boys = cache_db.load_artifact(f'regional_predictions_{year}_boys', [])
    updated_label = _updated_label(f'regional_predictions_{year}_girls', f'regional_predictions_{year}_boys')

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
    girls = cache_db.load_artifact(f'state_predictions_{year}_girls', dict(not_built))
    boys = cache_db.load_artifact(f'state_predictions_{year}_boys', dict(not_built))
    updated_label = _updated_label(f'state_predictions_{year}_girls', f'state_predictions_{year}_boys')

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
        page_subtitle="Unofficial lists. Scratches at Sectionals aren't shown.",
        coverage_unit='sectionals',
        completed_field='completed_sectionals',
        total_field='total_sectionals',
        missing_field='missing_sectionals',
        load_error="The Regional qualifiers didn't load. Try again.",
        detail_unavailable_text="That Regional's Sectional results aren't in yet.",
        api_status_url='/api/regional-qualifiers/status',
        api_detail_url='/api/regional-qualifiers',
        current_year=current_season(),
    )


@main_bp.route('/insights/state-qualifiers')
def state_qualifiers_page():
    return render_template(
        'insights/state-qualifiers.html',
        page_heading='Unofficial State Qualifiers',
        page_title='Unofficial State Qualifiers - Track Insights',
        page_description='Unofficial state qualifier lists.',
        page_subtitle="Unofficial lists. Scratches at Regionals aren't shown.",
        coverage_unit='regional meet results',
        completed_field='completed_regionals',
        total_field='total_regionals',
        missing_field='missing_regionals',
        load_error="The State qualifiers didn't load. Try again.",
        status_error="The State status didn't load. Try again.",
        pending_text="State qualifiers aren't in yet.",
        api_status_url='/api/state-qualifiers/status',
        api_detail_url='/api/state-qualifiers',
        current_year=current_season(),
    )



@main_bp.route('/meets')
@main_bp.route('/meets/<int:year>')
def meets_page(year=None):
    """Results: the visitor chooses. A season (the latest unless one is in the
    address) with its Boys and Girls State Meets side by side; picking one
    opens that bracket (meets_bracket). Nothing is loaded on a guess.
    The old ?season=&gender= addresses redirect to the new ones."""
    from ..queries.meet_results import GENDER_SLUGS, meet_seasons, meets_index

    seasons = meet_seasons()
    old_season = request.args.get('season', type=int)
    old_gender = (request.args.get('gender') or '').lower()
    if old_season or old_gender:
        y = old_season if old_season in seasons else (year or (seasons[0] if seasons else None))
        if y and old_gender in GENDER_SLUGS:
            return redirect(url_for('main.meets_bracket', year=y, gender=old_gender), code=301)
        return redirect(url_for('main.meets_page', year=y), code=301)
    if year is None:
        year = seasons[0] if seasons else None
    elif year not in seasons:
        abort(404)
    choices = [dict(gender=g, slug=g.lower(), index=meets_index(year, g)) for g in ('Boys', 'Girls')] if year else []
    return render_template('meets-choose.html', seasons=seasons, season=year, choices=choices)


@main_bp.route('/meets/<int:year>/<gender>')
def meets_bracket(year, gender):
    """One season's tournament for one gender, as a bracket: State, then each
    Regional with the Sectionals that feed it."""
    from ..queries.meet_results import GENDER_SLUGS, meet_seasons, meets_index

    seasons = meet_seasons()
    gender_name = GENDER_SLUGS.get(gender.lower())
    if not gender_name or year not in seasons:
        abort(404)
    return render_template('meets.html', index=meets_index(year, gender_name), seasons=seasons,
                           season=year, gender=gender_name)


@main_bp.route('/meets/<int:year>/<gender>/<meet_type>/<int:num>')
def meet_page(year, gender, meet_type, num):
    """One meet: team scores, then results event by event."""
    from ..queries.meet_results import GENDER_SLUGS, TYPE_SLUGS, meet_detail, meets_index

    gender_name = GENDER_SLUGS.get(gender.lower())
    type_name = TYPE_SLUGS.get(meet_type.lower())
    if not gender_name or not type_name:
        abort(404)
    detail = meet_detail(year, gender_name, type_name, num)
    if detail is None:
        abort(404)
    # The season's bracket fills the header's Change meet menu (_meet-filters.html).
    return render_template('meet.html', d=detail, index=meets_index(year, gender_name))


@main_bp.route('/school-dashboard/<int:school_id>')
@main_bp.route('/school-dashboard/<int:school_id>/<gender>/<season>')
def school_dashboard(school_id, gender=None, season=None):
    from ..services.school_page import page_html
    from ..services.school_story import season_story

    def render(payload, charts):
        return render_template('school-page.html', payload=payload, school_id=school_id,
                               chart_events=charts, story=season_story(payload))

    try:
        # The finished page, cached (compressed) until Track.db or the rankings
        # cache changes; see page_html.
        html = page_html(school_id, gender, season, render)
    except ValueError:
        abort(400)
    if html is None:
        abort(404)
    return html


@main_bp.route('/interviews')
def interviews_page():
    return render_template('interviews.html', videos=INTERVIEW_VIDEOS)


@main_bp.route('/results')
def results_page():
    return redirect(url_for('main.meets_page'), code=301)


@main_bp.route('/athlete-dashboard/<int:athlete_id>')
def athlete_dashboard(athlete_id):
    athlete = Athlete.query.options(joinedload(Athlete.school)).get(athlete_id)
    if athlete is None:
        abort(404)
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
    # Start-up already found that cards can't be painted here (a missing
    # package, font or brand file): say so at once instead of repeating ~300ms
    # of failing paint work on every request.
    if current_app.config.get('CARDS_RENDER_PROBLEM'):
        return Response('Card images are not available on this server yet.', status=503, mimetype='text/plain')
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
    theResponse = Response(cards.card_html(theCard, theDesign), mimetype='text/html')
    # The athlete page shows a deck of these (one frame each): let the browser
    # keep them for an hour rather than refetch every card on every visit.
    theResponse.headers['Cache-Control'] = 'public, max-age=3600'
    return theResponse


@main_bp.route('/athlete-dashboard/<int:athlete_id>/result/<int:meet_id>/<path:event_name>')
def athlete_result_detail(athlete_id, meet_id, event_name):
    result_type = request.args.get('result_type', 'Final')
    athlete = Athlete.query.options(joinedload(Athlete.school)).get(athlete_id)
    if athlete is None:
        abort(404)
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
    # ~28,000 URLs: built once per Track.db and host, not on every request.
    xml = _sitemap_xml(request.url_root, _db_fingerprint())
    return Response(xml, mimetype='application/xml')


@lru_cache(maxsize=4)
def _sitemap_xml(_root, _fingerprint):
    pages = [
        url_for('main.home', _external=True),
        url_for('main.search_page', _external=True),
        url_for('main.regional_predictions_2026_report_page', _external=True),
        url_for('main.percentiles_query_page', _external=True),
        url_for('main.regional_qualifiers_page', _external=True),
        url_for('main.state_qualifiers_page', _external=True),
        url_for('main.state_predictions_2026_report_page', _external=True),
        url_for('main.meets_page', _external=True),
        url_for('main.events_page', _external=True),
        url_for('main.interviews_page', _external=True),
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
    # Each season's Boys and Girls bracket (the Results pages).
    from ..queries.meet_results import meet_seasons
    for year in meet_seasons():
        for g in ('boys', 'girls'):
            pages.append(url_for('main.meets_bracket', year=year, gender=g, _external=True))
    for loc in pages:
        xml_entries.append(f'  <url><loc>{loc}</loc></url>')

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(xml_entries)
        + '\n</urlset>'
    )


@main_bp.route('/events/<gender_slug>/<event_slug>')
def gender_event_dashboard(gender_slug, event_slug):
    if gender_slug not in ('boys', 'girls'):
        abort(404)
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
        abort(404)

    available_genders = event_page["genders"]
    if fixed_gender is not None and fixed_gender not in available_genders:
        abort(404)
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
    # One address per event page for search engines: /100m?gender=Girls and
    # /events/girls/100m show the same page, so both name the second.
    canonical_url = url_for('main.gender_event_dashboard', gender_slug=gender.lower(),
                            event_slug=event_slug, _external=True)
    return render_template(
        'event-dashboard.html',
        canonical_url=canonical_url,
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
   
