"""Search

The site-wide search that matches athletes and schools.
"""

from sqlalchemy import or_

from .. import db
from ..models import Athlete, School
from ..event_dashboards import EVENT_DASHBOARDS

from .search_scoring import (
    _fuzzy_like_patterns,
    _is_close_word,
    _calculate_combined_score,
    _calculate_score,
)



def search_bar(query_text: str):
    """
    Search for schools and athletes matching the query.
    Returns a list of dicts with results sorted by a scoring algorithm:
    - +2 for exact word matches (bonus)
    - +1 for prefix matches
    - -999 for mismatches
    - Score divided by length of item
    - Position bonus for matches at start
    - Schools prioritized in ties
    """
    q = (query_text or "").strip().lower()
    if not q:
        return []
    
    query_words = q.split()
    
    # Exact and one-typo LIKE filters keep the database candidate set focused.
    school_filters = [
        School.school_name.ilike(f"%{pattern}%")
        for word in query_words
        for pattern in (word, *_fuzzy_like_patterns(word))
    ]

    # Get filtered schools (all that match - no limit)
    schools_query = (
        db.session.query(School.school_id, School.school_name)
        .filter(or_(*school_filters))
    ) if school_filters else None
    schools = schools_query.all() if schools_query is not None else []
    
    # Athlete candidates may match a query word in the name or school.
    athlete_filters = []
    for word in query_words:
        for pattern in (word, *_fuzzy_like_patterns(word)):
            like_pattern = f"%{pattern}%"
            athlete_filters.extend((
                Athlete.first.ilike(like_pattern),
                Athlete.last.ilike(like_pattern),
                School.school_name.ilike(like_pattern),
            ))

    # Get filtered athletes (all that match - no limit)
    if athlete_filters:
        athletes_query = (
            db.session.query(
                Athlete.athlete_id,
                Athlete.first,
                Athlete.last,
                Athlete.gender,
                Athlete.graduation_year,
                School.school_name.label("school_name"),
            )
            .join(School, Athlete.school_id == School.school_id, isouter=True)
            .filter(or_(*athlete_filters))
        )
        athletes = athletes_query.all()
    else:
        athletes = []
    
    results = []

    searchable_pages = (
        {
            "id": "regional-qualifiers",
            "name": "Unofficial Regional Qualifiers",
            "url": "/insights/regional-qualifiers",
        },
        {
            "id": "state-qualifiers",
            "name": "Unofficial State Qualifiers",
            "url": "/insights/state-qualifiers",
        },
    )
    for page in searchable_pages:
        page_words = page["name"].lower().split()
        if all(any(candidate.startswith(word) or _is_close_word(word, candidate)
                   for candidate in page_words) for word in query_words):
            results.append({
                "type": "page",
                "id": page["id"],
                "name": page["name"],
                "url": page["url"],
                "score": len(query_words),
                "priority": 0,
            })

    # Put event pages first when the query matches a dashboard's search terms,
    # so common event names are not pushed out by athlete/school matches.
    gender_words = {
        word for word in query_words
        if any(_is_close_word(word, gender) or gender.startswith(word)
               for gender in ('boys', 'girls') if len(word) >= 3)
    }
    requested_genders = {
        gender for gender in ('boys', 'girls')
        if any(_is_close_word(word, gender) or gender.startswith(word) for word in gender_words)
    }
    event_words = [word for word in query_words if word not in gender_words]
    for event_page in EVENT_DASHBOARDS:
        if not event_words:
            continue
        for gender in event_page['genders']:
            if requested_genders and gender.lower() not in requested_genders:
                continue
            searchable_words = set(
                (f"{gender} {event_page['label']} {event_page['event']} "
                 + " ".join(event_page['search_terms'])).lower().replace('×', 'x').split()
            )
            # Distances like 100m and 200m differ by one character, so a word
            # with a digit must match exactly instead of as a typo.
            if all(any(word == candidate if any(ch.isdigit() for ch in word)
                       else _is_close_word(word, candidate)
                       for candidate in searchable_words)
                   for word in event_words):
                results.append({
                    "type": "event",
                    "id": f"{gender.lower()}-{event_page['slug']}",
                    "name": f"{gender} {event_page['label']}",
                    "url": f"/events/{gender.lower()}/{event_page['slug']}",
                    "score": len(event_words),
                    "priority": 0,
                })
    
    # Score schools
    for school_id, school_name in schools:
        score = _calculate_score(school_name, query_words)
        if score > -20:  # Only include if at least one match
            results.append({
                "type": "school",
                "id": school_id,
                "name": school_name,
                "score": score,
                "priority": 1  # Schools have higher priority
            })
    
    # Score athletes
    for athlete in athletes:
        athlete_id = athlete.athlete_id
        athlete_name = f"{athlete.first} {athlete.last}".strip()
        school_name = getattr(athlete, "school_name", "") or ""
        
        # Calculate combined score: check if query words match across name + school
        score = _calculate_combined_score(athlete_name, school_name, query_words)
        
        if score > -20:  # Only include if at least one match
            results.append({
                "type": "athlete",
                "id": athlete_id,
                "name": athlete_name,
                "school": school_name or None,
                "gender": athlete.gender,
                "graduation_year": athlete.graduation_year,
                "classYear": athlete.graduation_year,
                "score": score,
                "priority": 2  # Athletes have lower priority
            })
    
    # Sort by priority first (schools before athletes), then by score
    results.sort(key=lambda x: (x["priority"], -x["score"]))
    
    # Remove score and priority from final results
    for r in results:
        del r["score"]
        del r["priority"]
    
    return results[:20]  # Limit to top 20 results
