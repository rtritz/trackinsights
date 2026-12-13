"""Search

The site-wide search box: athletes, schools, event pages and a few report pages.

Speed: every athlete and school is loaded once into an in-memory word index
(_search_index), rebuilt automatically when Track.db changes (it is an
lru_cache, cleared with the other query caches). A search looks words up in
that index instead of sending the database ~150 fuzzy LIKE patterns joined
across every athlete, which took 0.5-2 seconds per keystroke.

Accuracy: every result is scored by how strongly it matches (search_scoring.
match_score) -- an exact full-name match beats a prefix, a prefix beats a typo,
a match on the result's own name beats a match on an athlete's school, and a
name the query covers completely beats a longer one. Results come back best
first; the browser shows them in this order. Type only breaks ties (events and
report pages, then schools, then athletes).
"""
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache

from .. import db
from ..models import Athlete, School
from ..event_dashboards import EVENT_DASHBOARDS

from .search_scoring import _is_close_word, match_score


MAX_QUERY_CHARS = 100
MAX_QUERY_WORDS = 6
MAX_RESULTS = 20

# Equal scores: pages and events first, then schools, then athletes.
_TYPE_ORDER = {'page': 0, 'event': 0, 'school': 1, 'athlete': 2}

_SEARCHABLE_PAGES = (
    {"id": "regional-qualifiers", "name": "Unofficial Regional Qualifiers", "url": "/insights/regional-qualifiers"},
    {"id": "state-qualifiers", "name": "Unofficial State Qualifiers", "url": "/insights/state-qualifiers"},
)


def _words(text):
    return (text or "").lower().split()


@lru_cache(maxsize=1)
def _search_index():
    """Every school and athlete, with a word -> entries map for lookup.

    Returns (entries, by_word, vocabulary): entries are dicts; by_word maps each
    lower-case word of a name (and, for athletes, of their school) to the
    entry indexes containing it; vocabulary is the sorted list of those words,
    for prefix lookup.
    """
    entries = []
    for school_id, school_name in db.session.query(School.school_id, School.school_name).all():
        if school_name:
            entries.append({"type": "school", "id": school_id, "name": school_name,
                            "name_words": _words(school_name), "school_words": []})
    athletes = (
        db.session.query(Athlete.athlete_id, Athlete.first, Athlete.last, Athlete.gender,
                         Athlete.graduation_year, School.school_name)
        .outerjoin(School, Athlete.school_id == School.school_id)
        .all()
    )
    for athlete_id, first, last, gender, grad_year, school_name in athletes:
        name = f"{first or ''} {last or ''}".strip()
        if not name:
            continue
        entries.append({"type": "athlete", "id": athlete_id, "name": name, "school": school_name or None,
                        "gender": gender, "graduation_year": grad_year,
                        "name_words": _words(name), "school_words": _words(school_name)})
    by_word = defaultdict(set)
    for index, entry in enumerate(entries):
        for word in entry["name_words"] + entry["school_words"]:
            by_word[word].add(index)
    return entries, dict(by_word), sorted(by_word)


def _matching_words(query_word, vocabulary):
    """Index words a query word can match: itself, words it starts, one-typo words."""
    found = []
    start = bisect_left(vocabulary, query_word)
    for word in vocabulary[start:]:
        if not word.startswith(query_word):
            break
        found.append(word)
    if len(query_word) >= 4:
        found.extend(w for w in vocabulary
                     if abs(len(w) - len(query_word)) <= 1 and w not in found and _is_close_word(query_word, w))
    return found


def _candidates(query_words):
    """Entries where every query word matches some word of the name or school."""
    entries, by_word, vocabulary = _search_index()
    matched = None
    for query_word in query_words:
        hits = set()
        for word in _matching_words(query_word, vocabulary):
            hits |= by_word[word]
        matched = hits if matched is None else matched & hits
        if not matched:
            return []
    return [entries[i] for i in matched]


def _page_and_event_results(query_words):
    results = []
    for page in _SEARCHABLE_PAGES:
        score = match_score(query_words, _words(page["name"]))
        if score is not None:
            results.append(dict(page, type="page", score=score))

    # A gender word narrows the event pages ("girls 100m"); the rest must match
    # the event's own words. Distances like 100m and 200m differ by one
    # character, so a word with a digit must match exactly, not as a typo.
    gender_words = {w for w in query_words if len(w) >= 3 and any(
        g.startswith(w) or _is_close_word(w, g) for g in ('boys', 'girls'))}
    genders = {g for g in ('boys', 'girls') if any(g.startswith(w) or _is_close_word(w, g) for w in gender_words)}
    event_words = [w for w in query_words if w not in gender_words]
    if not event_words:
        return results
    for page in EVENT_DASHBOARDS:
        for gender in page['genders']:
            if genders and gender.lower() not in genders:
                continue
            words = set((f"{page['label']} {page['event']} " + " ".join(page['search_terms']))
                        .lower().replace('×', 'x').split())
            if all(any(w == c if any(ch.isdigit() for ch in w) else (c.startswith(w) or _is_close_word(w, c))
                       for c in words) for w in event_words):
                name = f"{gender} {page['label']}"
                score = match_score(query_words, _words(name)) or match_score(event_words, sorted(words)) or 1.0
                results.append({"type": "event", "id": f"{gender.lower()}-{page['slug']}", "name": name,
                                "url": f"/events/{gender.lower()}/{page['slug']}", "score": score})
    return results


def search_bar(query_text: str):
    """Athletes, schools, event pages and report pages matching the query,
    strongest match first (see the module docstring). At most 20."""
    q = (query_text or "").strip().lower()[:MAX_QUERY_CHARS]
    query_words = q.split()[:MAX_QUERY_WORDS]
    if not query_words:
        return []

    results = _page_and_event_results(query_words)
    for entry in _candidates(query_words):
        score = match_score(query_words, entry["name_words"], entry["school_words"])
        if score is None:
            continue
        item = {"type": entry["type"], "id": entry["id"], "name": entry["name"], "score": score}
        if entry["type"] == "athlete":
            item.update(school=entry["school"], gender=entry["gender"],
                        graduation_year=entry["graduation_year"], classYear=entry["graduation_year"])
        results.append(item)

    results.sort(key=lambda r: (-r["score"], _TYPE_ORDER[r["type"]], r["name"].lower()))
    for r in results:
        del r["score"]
    return results[:MAX_RESULTS]
