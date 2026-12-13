"""Fuzzy match scoring for the site-wide search box.

Pure string work: no database, no models, no Flask. Split out of shared.py
because nothing else in the package needs it and it needs nothing else -- it
can be read, and tested, entirely on its own.
"""
import re


def _is_close_word(query_word: str, text_word: str) -> bool:
    """Return whether two words differ by one insertion, deletion, swap, or typo."""
    query_word = query_word.lower()
    text_word = text_word.lower()
    if query_word == text_word:
        return True
    if min(len(query_word), len(text_word)) < 4 or abs(len(query_word) - len(text_word)) > 1:
        return False

    if len(query_word) == len(text_word):
        different = [i for i, (left, right) in enumerate(zip(query_word, text_word)) if left != right]
        if len(different) == 1:
            return True
        if len(different) == 2 and different[1] == different[0] + 1:
            first, second = different
            return query_word[first] == text_word[second] and query_word[second] == text_word[first]
        return False

    longer, shorter = (query_word, text_word) if len(query_word) > len(text_word) else (text_word, query_word)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


def _word_match(query_word, words):
    """(quality, position) of a query word's best match among words:
    3 exact, 2 the word starts with it, 1 one typo away; (0, None) if none."""
    best = (0, None)
    for position, word in enumerate(words):
        if word == query_word:
            return 3, position
        if word.startswith(query_word):
            quality = 2
        elif _is_close_word(query_word, word):
            quality = 1
        else:
            continue
        if quality > best[0]:
            best = (quality, position)
    return best


def match_score(query_words, name_words, school_words=()):
    """How strongly a result matches the query, or None if it doesn't.

    Every query word must match a word of the result's name or -- for an
    athlete -- of their school. The score, higher is better:

      - each word: 3 exact, 2 prefix, 1 one typo, averaged over the query; a
        word matched only in the school counts 30% (so "park tudor" ranks the
        school Park Tudor above its athletes);
      - when every word is in the name: +3 if the query IS the name, + the
        share of the name the query covers (so "Park Tudor" beats a longer
        name containing it), +0.5 if the words are in the name's order, +0.3
        if the first query word starts the name.
    """
    if not name_words or not query_words:
        return None
    total = 0.0
    positions = []
    for query_word in query_words:
        quality, position = _word_match(query_word, name_words)
        school_quality, _ = _word_match(query_word, school_words)
        # A stronger match on the school wins over a weaker one on the name:
        # "park" exactly in "Park Tudor" beats "park" as a typo of "Mark".
        if quality and quality >= school_quality:
            total += quality
            positions.append(position)
            continue
        if not school_quality:
            return None
        total += 0.3 * school_quality
    score = total / len(query_words)
    if len(positions) == len(query_words):
        if query_words == list(name_words):
            score += 3
        score += len(set(positions)) / len(name_words)
        if positions == sorted(positions):
            score += 0.5
        if positions[0] == 0:
            score += 0.3
    return round(score, 4)


def _normalize_name_text(value: str) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"[^a-zA-Z\s]", " ", value)
    return " ".join(cleaned.lower().split())
