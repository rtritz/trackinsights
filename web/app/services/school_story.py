"""The season write-up at the top of the school page.

Two parts: a short lede (the team's finish and who advanced) and the honors
behind "Read more" -- one sentence per athlete or relay that tells everything
they earned across the rounds, instead of one sentence per round that names
the same athlete again and again.

Written here rather than in the template so it can remember who has already
been named: an athlete gets their full name and grade once, then their last
name, and their events are repeated only when they change.

Only what the team did is said -- never who fell short. Honors are finals
only: a prelim place is not a title.
"""

import re

from flask import url_for
from markupsafe import Markup, escape

from ..queries.formatting import _ordinal

# A round's names are listed when it has at most this many athletes and relays
# in it; bigger groups are counted instead.
NAME_LIMIT = 3
STAGES = ('Sectional', 'Regional', 'State')
_GRADES = {'FR': 'Fr.', 'SO': 'So.', 'JR': 'Jr.', 'SR': 'Sr.'}
_SUFFIXES = {'jr', 'jr.', 'sr', 'sr.', 'ii', 'iii', 'iv'}
_HIGHLIGHT = 'font-semibold text-primary'
_NUMBER_WORDS = {2: 'Both', 3: 'All three'}


def display_name(name):
    """Stored names are often ALL CAPS; show them in title case."""
    name = (name or '').strip()
    if name and name.isupper():
        name = ' '.join(w.upper() if w.lower() in ('ii', 'iii', 'iv') else w for w in name.title().split())
    return name


def last_name(name):
    words = display_name(name).split()
    while len(words) > 1 and words[-1].lower().rstrip(',') in _SUFFIXES:
        words.pop()
    return words[-1] if words else ''


def event_words(event):
    """The event as it reads in a sentence: "100m", "300m hurdles", "high jump"."""
    event = event or 'event'
    match = re.fullmatch(r'(\d+) Meters', event)
    if match:
        return f'{match.group(1)}m'
    match = re.fullmatch(r'(\d+) Hurdles', event)
    if match:
        return f'{match.group(1)}m hurdles'
    return event.lower()


def relay_name(event):
    """Relays have no reliable rosters, so a relay is named by its event."""
    return (event or 'Relay').replace(' x ', '×')


def _hl(text):
    return Markup('<span class="%s">%s</span>') % (_HIGHLIGHT, text)


def _plural(n, word, many=None):
    return f'{n:g} {word if n == 1 else (many or word + "s")}'


def _people(athletes, relays):
    if athletes and relays:
        return f'{_plural(athletes, "athlete")} and {_plural(relays, "relay")}'
    return _plural(relays, 'relay') if relays else _plural(athletes, 'athlete')


def _join(items, loose=False):
    """"a, b and c". loose=True puts a comma before "and" for two items whose
    parts already contain "and" ("the 800m and 1600m, and the 4×400 Relay")."""
    items = [Markup(i) for i in items]
    if len(items) < 2:
        return items[0] if items else Markup('')
    if len(items) == 2:
        return items[0] + (Markup(', and ') if loose else Markup(' and ')) + items[1]
    return Markup(', ').join(items[:-1]) + Markup(', and ') + items[-1]


def _key(row):
    return ('relay', row.get('event')) if row.get('is_relay') else ('athlete', row.get('athlete_id') or row.get('name'))


class _Writer:
    def __init__(self, event_order, grades, rows_by_round):
        self.order = event_order
        self.grades = grades
        self.named = {}          # key -> the events last stated for it
        # A last name shared by two of the team's athletes stays a full name.
        surnames = {}
        for rows in rows_by_round:
            for r in rows:
                if not r.get('is_relay'):
                    surnames.setdefault(last_name(r.get('name')).lower(), set()).add(_key(r))
        self.ambiguous = {s for s, keys in surnames.items() if len(keys) > 1}

    def sort_events(self, events):
        return sorted(events, key=lambda e: (self.order.get(e, 99), e))

    def subject(self, row, cap=False):
        """The first mention: linked full name and grade (or "the 4×400 Relay");
        later mentions: the linked last name."""
        key = _key(row)
        if row.get('is_relay'):
            return Markup('%s %s') % ('The' if cap else 'the', _hl(relay_name(row.get('event'))))
        first = key not in self.named
        full = display_name(row.get('name')) or 'Athlete'
        short = last_name(row.get('name'))
        text = full if first or not short or short.lower() in self.ambiguous else short
        name = escape(text)
        if row.get('athlete_id'):
            href = url_for('main.athlete_dashboard', athlete_id=row['athlete_id'])
            name = Markup('<a class="%s no-underline transition hover:text-primary/70" href="%s">%s</a>') % (
                _HIGHLIGHT, href, text)
        grade = _GRADES.get((self.grades.get(row.get('athlete_id')) or '').upper())
        if first and grade:
            name += Markup(' (%s)') % grade
        self.named.setdefault(key, None)
        return name

    def parts(self, rows, cap=False):
        """One (subject, events, multi) per athlete or relay, in meet-program
        order: subject "Jane Doe (Jr.)" or "the 4×400 Relay"; events " in the
        100m with a PR of 12.10" (empty for a relay, or for an athlete whose
        events were already given and haven't changed); multi when the events
        part has its own "and" ("in the 800m and 1600m")."""
        groups = {}
        for row in sorted(rows, key=lambda r: (self.order.get(r.get('event'), 99), r.get('event') or '')):
            groups.setdefault(_key(row), []).append(row)
        out = []
        for index, (key, group) in enumerate(groups.items()):
            first_row = group[0]
            events = self.sort_events({r.get('event') for r in group})
            subject = self.subject(first_row, cap=cap and index == 0)
            tail, multi = Markup(''), False
            if not first_row.get('is_relay'):
                if self.named.get(key) != events:
                    prs = {r.get('event'): r.get('pr_mark') for r in group if r.get('pr') and r.get('pr_mark')}
                    if len(events) == 1:
                        tail = Markup(' in the %s') % event_words(events[0])
                        if prs:
                            tail += Markup(' with a ') + _hl(f'PR of {prs[events[0]]}')
                    else:
                        bits = []
                        for e in events:
                            bit = escape(event_words(e))
                            if prs.get(e):
                                bit += Markup(' (') + _hl(f'PR of {prs[e]}') + Markup(')')
                            bits.append(bit)
                        tail = Markup(' in the ') + _join(bits)
                        multi = True
                self.named[key] = events
            out.append((subject, tail, multi))
        return out

    def clause(self, rows, verb, cap=False, others='along'):
        """The verb right after the first name, its event after the verb, the
        way people say it: "Sam Housten (So.) advanced to Regionals in the
        3200m" -- not "Sam Housten (So.) in the 3200m advanced to Regionals".
        More names follow the first:
          others='along'  -- ", along with Jane Doe (Jr.) in the 100m and the
                             4×400 Relay" (a sentence of its own);
          others='and'    -- "Doe placing in the 100m and Smith in the 3200m"
                             (inside "with ..."; the verb is understood for
                             the rest, so entries with an event go first).
                             Relays after them say the verb again -- "and the
                             4×800 Relay also placing" -- or "Johnson placing
                             in the 800m and the 4×800 Relay" reads as if
                             Johnson ran the relay too."""
        parts = self.parts(rows, cap=cap)
        if not parts:
            return Markup('')
        if others == 'and':
            parts.sort(key=lambda p: not p[1])
        loose = any(m for _, _, m in parts)
        subject, tail, _ = parts[0]
        head = subject + Markup(' ') + Markup(verb) + tail
        rest = [sub + t for sub, t, _ in parts[1:]]
        if not rest:
            return head
        if others == 'and':
            if not tail:   # relays only: "the 4×100 Relay and 4×400 Relay placing"
                return _join([sub for sub, _, _ in parts]) + Markup(' ') + Markup(verb)
            tailed = [sub + t for sub, t, _ in parts[1:] if t]
            bare = [sub for sub, t, _ in parts[1:] if not t]
            items = [head] + tailed
            if bare:
                items.append(_join(bare) + Markup(' also ') + Markup(verb))
            return _join(items, loose=loose or len(bare) > 1 or (bool(bare) and len(items) > 1))
        return head + Markup(', along with ') + _join(rest, loose=loose)

    # ------------------------------------------------------------ honors
    def honor_sentence(self, honors):
        """Everything one athlete or relay earned, in one sentence: "Warner won
        the Sectional title in the high jump (5'4") and was Regional runner-up.\""""
        row = honors[0]
        by_event = {}
        for h in honors:
            e = by_event.setdefault(h['event'], dict(titles=[], runners=[], state=None, marks={}))
            stage = h['stage']
            if stage == 'State':
                e['state'] = h['place']
            elif h['place'] == 1:
                e['titles'].append(stage)
            else:
                e['runners'].append(stage)
            e['marks'][stage] = h.get('mark')
        # Events with the same Sectional/Regional story are told together:
        # "was Sectional runner-up in the shot put (33'10") and discus (100'11")",
        # with each one's State place listed after.
        stories = {}
        for event in self.sort_events(by_event):
            e = by_event[event]
            stories.setdefault((tuple(e['titles']), tuple(e['runners']), bool(e['state'])), []).append(event)
        relay = row.get('is_relay')

        def marked(event, stage, with_event=True):
            mark = by_event[event]['marks'].get(stage)
            words = event_words(event) if with_event and not relay else ''
            text = Markup('%s (%s)') % (words, mark) if words and mark else (
                escape(words) if words else (Markup('(%s)') % mark if mark else Markup('')))
            return text

        def state_phrase(events, lead):
            """"went on to place 5th in the long jump (18'4") and 6th in the 200m
            (24.76) at State", or for one event already named, "went on to place
            7th at State (9:04.80)"."""
            named = lead and not relay or len(events) > 1
            if not named:
                place = by_event[events[0]]['state']
                verb = ('won the State title' if lead else 'went on to win the State title') if place == 1 else (
                    f'placed {_ordinal(place)} at State' if lead else f'went on to place {_ordinal(place)} at State')
                mark = marked(events[0], 'State', with_event=False)
                return Markup('%s %s') % (verb, mark) if mark else escape(verb)
            titles = [e for e in events if by_event[e]['state'] == 1]
            places = sorted((e for e in events if by_event[e]['state'] != 1), key=lambda e: by_event[e]['state'])
            pieces = []
            if titles:
                verb = ('won' if lead else 'win') + (' the State title in the ' if len(titles) == 1 else ' State titles in the ')
                pieces.append(Markup(verb) + _join([marked(e, 'State') for e in titles]))
            if places:
                items = [Markup('%s in the %s') % (_ordinal(by_event[e]['state']), marked(e, 'State')) for e in places]
                pieces.append(Markup('placed ' if lead else 'place ') + _join(items) + Markup(' at State'))
            phrase = _join(pieces)
            return phrase if lead else Markup('went on to ') + phrase

        def round_phrase(stage, kind, event=None, after=None):
            """One round with its own mark: "was Sectional runner-up in the 100m
            (10.54)", or after an earlier round of the same kind just "Regional
            runner-up (10.56)" / "the Regional title (10.48)". Every round names
            the mark run in that round, so a Sectional mark is never read as the
            Regional one."""
            if after == kind:
                words = f'the {stage} title' if kind == 'title' else f'{stage} runner-up'
            else:
                words = f'won the {stage} title' if kind == 'title' else f'was {stage} runner-up'
            if event is None:
                mark = marked(events_now[0], stage, with_event=False)
                return Markup('%s %s') % (words, mark) if mark else escape(words)
            return Markup('%s in the %s') % (words, event)

        clauses = []
        for (titles, runners, has_state), events in sorted(
                stories.items(), key=lambda kv: min(_story_rank((kv[0][0], kv[0][1], by_event[e]['state'])) for e in kv[1])):
            # The rounds in the order they happened.
            seq = sorted([(st, 'title') for st in titles] + [(st, 'runner') for st in runners],
                         key=lambda x: STAGES.index(x[0]))
            # Every mark sits next to the round it was run in. Two rounds of the
            # same kind stay merged with both marks in order: "was Sectional and
            # Regional runner-up in the 100m (10.54 and 10.56)". Mixed rounds
            # are told one by one: "was Sectional runner-up in the long jump
            # (22-5) and won the Regional title (23-0)". Events share a clause
            # when their story is the same.
            def both_marks(e):
                return all(by_event[e]['marks'].get(st) for st, _ in seq)
            same_kind = len(seq) == 2 and seq[0][1] == seq[1][1] and all(both_marks(e) for e in events)
            groups = [events] if len(seq) <= 1 or same_kind or len(events) == 1 else [[e] for e in events]
            for events_now in groups:
                if same_kind:
                    words = 'won Sectional and Regional titles' if seq[0][1] == 'title' else 'was Sectional and Regional runner-up'
                    def pair(e):
                        marks = Markup(' and ').join(escape(by_event[e]['marks'][st]) for st, _ in seq)
                        return Markup('(%s)') % marks if relay else Markup('%s (%s)') % (event_words(e), marks)
                    if relay:
                        head = Markup('%s %s') % (words, pair(events_now[0]))
                    else:
                        head = Markup('%s in the %s') % (words, _join([pair(e) for e in events_now]))
                    rounds = [head]
                elif seq:
                    first_stage, first_kind = seq[0]
                    if relay:
                        head = round_phrase(first_stage, first_kind)
                    else:
                        head = round_phrase(first_stage, first_kind,
                                            event=_join([marked(e, first_stage) for e in events_now]))
                    rounds = [head] + [round_phrase(st, kind, after=seq[i][1])
                                       for i, (st, kind) in enumerate(seq[1:])]
                if seq:
                    clause = Markup(' and ').join(rounds)
                    if has_state:
                        clause += Markup(', and ' if len(rounds) > 1 or len(events_now) > 1 else ' and ') + state_phrase(events_now, lead=False)
                else:
                    clause = state_phrase(events_now, lead=True)
                clauses.append(clause)
        return self.subject(row, cap=True) + Markup(' ') + _join(clauses, loose=len(clauses) == 2) + Markup('.')


def _story_rank(sig):
    titles, runners, state = sig
    if state:
        return (0, state)
    if 'Regional' in titles:
        return (1, 0)
    if 'Regional' in runners:
        return (2, 0)
    return (3, 0 if titles else 1)


def _honors(lists):
    """Finals-only honors by athlete/relay: Sectional and Regional titles and
    runner-up finishes, and top-9 finishes at State."""
    out = {}
    for stage in STAGES:
        for r in lists.get(stage) or []:
            place = r.get('place')
            if r.get('prelim') or not place or place <= 0:
                continue
            if (stage == 'State' and r.get('placer')) or (stage != 'State' and place <= 2):
                out.setdefault(_key(r), []).append(dict(r, stage=stage))
    return out


def season_story(payload):
    """{'lede': Markup, 'more': Markup or None} for a season view; None for All-Time."""
    if not payload or payload.get('is_all_time'):
        return None
    summary = payload.get('summary') or {}
    school = payload.get('school') or {}
    season = payload.get('season')
    who = f"{school.get('name') or 'School'} {(payload.get('gender') or '').lower()}"
    pending = summary.get('pending') or []
    if 'Sectional' in pending:
        return dict(lede=Markup('%s playoff results are pending.') % season, more=None)
    lists = summary.get('qualifier_details') or {}
    order = {e.get('name'): i for i, e in enumerate(payload.get('events') or [])}
    grades = {r.get('athlete_id'): r.get('grade') for r in (payload.get('results') or {}).get('rows') or []
              if r.get('athlete_id') and r.get('grade')}
    w = _Writer(order, grades, [lists.get(s) or [] for s in STAGES])

    def n(key):
        return summary.get(key) or 0
    s_pl, s_pl_r = n('sectional_placer_athletes'), n('sectional_placer_relays')
    r_q, r_q_r, r_pl = n('regional_qualifier_athletes'), n('regional_qualifier_relays'), n('regional_placers')
    st_q, st_q_r, st_pl = n('state_qualifier_athletes'), n('state_qualifier_relays'), n('state_placers')
    sectional = summary.get('sectional_team') or {}
    if not (sectional.get('rank') or s_pl or s_pl_r or r_q or r_q_r):
        return dict(lede=Markup('%s have no recorded playoff results for %s.') % (who, season), more=None)

    out = []
    rank = sectional.get('rank')
    regional_team, state_team = summary.get('regional_team') or {}, summary.get('state_team') or {}
    # Team titles and runner-up finishes across the rounds, told once in the
    # first sentence ("won Sectional, Regional and State titles") instead of
    # "won Sectionals. The team won its Regional and won the State title."
    team_ranks = [('Sectional', rank), ('Regional', regional_team.get('rank')), ('State', state_team.get('rank'))]
    wins = [st for st, r in team_ranks if r == 1]
    seconds = [st for st, r in team_ranks if r == 2]
    merged = rank in (1, 2)
    if merged:
        bits = []
        if len(wins) > 1:
            bits.append(Markup('won ') + _hl(_join(wins) + ' titles'))
        elif wins:
            bits.append(Markup('won ') + _hl({'Sectional': 'Sectionals', 'Regional': 'its Regional',
                                              'State': 'the State title'}[wins[0]]))
        if seconds:
            bits.append(Markup('finished ') + _hl(_join(seconds) + ' runner-up'))
        finish = _join(bits)
    elif rank:
        total = sectional.get('total_teams')
        finish = Markup('placed ') + _hl(_ordinal(rank) + (f' of {total}' if total else '')) + Markup(' at Sectionals')
    else:
        finish = Markup('competed at Sectionals')
    sentence = Markup('%s %s') % (who, finish)
    # Names only when there are few; the counts live in the round cards below.
    if (s_pl or s_pl_r) and s_pl + s_pl_r <= NAME_LIMIT:
        sentence += Markup(', with ') + w.clause(lists.get('Sectional') or [], 'placing', others='and')
    out.append(sentence + Markup('.'))

    if 'Regional' in pending:
        out.append(Markup('Regional results are pending.'))
    elif r_q or r_q_r:
        regional_rows = lists.get('Regional') or []
        if r_q + r_q_r <= NAME_LIMIT:
            out.append(w.clause(regional_rows, 'advanced to Regionals', cap=True) + Markup('.'))
        if 'State' in pending:
            out.append(Markup('State results are pending.'))
        elif st_q or st_q_r:
            state_rows = lists.get('State') or []
            state_keys = {_key(r) for r in state_rows}
            if st_q + st_q_r <= NAME_LIMIT:
                # Everyone named for Regionals went on: "Both went on to compete at State."
                everyone = (r_q + r_q_r <= NAME_LIMIT and len(state_keys) > 1
                            and state_keys == {_key(r) for r in regional_rows}
                            and all(w.named.get(k) == w.sort_events({r.get('event') for r in state_rows if _key(r) == k})
                                    for k in state_keys if k[0] == 'athlete'))
                at_state = Markup('went on to compete at ') + _hl('State')
                if everyone:
                    out.append(Markup(_NUMBER_WORDS.get(len(state_keys), 'All')) + Markup(' ') + at_state + Markup('.'))
                else:
                    out.append(w.clause(state_rows, at_state, cap=True) + Markup('.'))

    honors_team = []
    if merged:
        pass   # already told in the first sentence
    elif regional_team.get('rank') == 1:
        honors_team.append(Markup('won its ') + _hl('Regional'))
    elif regional_team.get('rank') == 2:
        honors_team.append(Markup('finished ') + _hl('Regional runner-up'))
    if merged:
        pass
    elif state_team.get('rank') == 1:
        honors_team.append(Markup('won the ') + _hl('State title'))
    elif state_team.get('rank') == 2:
        honors_team.append(Markup('finished ') + _hl('State runner-up'))
    if honors_team:
        out.append(Markup('The team ') + Markup(' and ').join(honors_team) + Markup('.'))

    honors = _honors(lists)
    # Best honor first: State titles and places, then Regional, then Sectional.
    def best(hs):
        return min(_story_rank(((h['stage'],) if h['stage'] != 'State' and h['place'] == 1 else (),
                                (h['stage'],) if h['stage'] != 'State' and h['place'] == 2 else (),
                                h['place'] if h['stage'] == 'State' else None)) for h in hs)
    ranked = sorted(honors.values(), key=lambda hs: (best(hs), min(order.get(h['event'], 99) for h in hs)))
    more = Markup(' ').join(w.honor_sentence(hs) for hs in ranked) if ranked else None
    return dict(lede=Markup(' ').join(out), more=more)
