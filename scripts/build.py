#!/usr/bin/env python3
"""Build a portable static page without network access or JS dependencies."""
import json
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import history_register
import reviewed_walkovers
import identity_corrections  # noqa: E402
import ranking_history  # noqa: E402
import standings  # noqa: E402

RANKING_FORMAT = 'ranking-snapshots-v1'


def ranking_moves(rows):
    """Give each ranking row the athlete's position in their category's previous list.

    previous_rank is the rank in the category's previous published list, 0 when the
    athlete was not in it, and None for a category's first list. Only lists of the
    same category are compared, at its consecutive published dates.
    """
    from collections import defaultdict
    lists = defaultdict(dict)
    for row in rows:
        lists[(row['category'], row['date'])][row['player_id']] = row
    dates = defaultdict(list)
    for category, date in lists:
        dates[category].append(date)
    for category, published in dates.items():
        published.sort()
        for before, date in zip([None]+published[:-1], published):
            earlier = lists[(category, before)] if before else None
            for player, row in lists[(category, date)].items():
                row['previous_rank'] = None if earlier is None else earlier[player]['rank'] if player in earlier else 0
    return rows


def pack_rankings(rows):
    """Compact ranking rows for the site: per-snapshot fields (date, category, source)
    are stored once and clubs by index. Row ids are omitted; the CSVs keep them. A row
    ends with its previous_rank when it has one (see ranking_moves)."""
    snapshots, clubs, by_snapshot, by_club, packed = [], [], {}, {}, []
    for r in rows:
        key = (r['date'], r['category'], r.get('source_id', ''), r.get('source_url', ''))
        if key not in by_snapshot:
            by_snapshot[key] = len(snapshots)
            snapshots.append(list(key))
        club = r.get('club_id', '') or ''
        if club not in by_club:
            by_club[club] = len(clubs)
            clubs.append(club)
        row = [by_snapshot[key], r['player_id'], r['rank'], r.get('points'), by_club[club]]
        if r.get('previous_rank') is not None:
            row.append(r['previous_rank'])
        packed.append(row)
    return {'format': RANKING_FORMAT, 'snapshots': snapshots, 'clubs': clubs, 'rows': packed}


MATCH_RANK_FORMAT = 'match-ranks-v1'


def match_ranks(data):
    """Both players' official positions on the day of each completed singles match.

    The ranking in force is the latest snapshot published on or before the match
    date. Positions are read from the widest list of that snapshot that holds both
    players (the senior list of their gender, which includes its juniors), or the
    one player's widest list when only one is ranked. Matches before the first
    snapshot, between two unranked players, or between players with no list in
    common get no entry. This joins two source tables; nothing is estimated.
    Returns {match id: (snapshot date, category, position 1, position 2)}.
    """
    from bisect import bisect_right
    from collections import Counter, defaultdict
    positions, sizes = defaultdict(lambda: defaultdict(dict)), Counter()
    for row in data.get('rankings', []):
        positions[row['date']][row['player_id']][row['category']] = row['rank']
        sizes[row['date'], row['category']] += 1
    dates, context = sorted(positions), {}
    for m in data.get('matches', []):
        index = bisect_right(dates, m.get('date') or '')-1
        if m['status'] != 'completed' or index < 0:
            continue
        date = dates[index]
        first, second = positions[date].get(m['player1_id'], {}), positions[date].get(m['player2_id'], {})
        lists = [c for c in first if c in second] if first and second else list(first or second)
        if lists:
            category = max(lists, key=lambda c: (sizes[date, c], c))
            context[m['id']] = (date, category, first.get(category), second.get(category))
    return context


def pack_match_ranks(context, ids=None):
    """Compact form for the site: snapshot dates and categories are stored once."""
    dates, categories, rows = {}, {}, {}
    for ident in sorted(context if ids is None else ids):
        if ident in context:
            date, category, first, second = context[ident]
            rows[ident] = [dates.setdefault(date, len(dates)), categories.setdefault(category, len(categories)), first, second]
    return {'format': MATCH_RANK_FORMAT, 'dates': list(dates), 'categories': list(categories), 'rows': rows}


def mark_reviewed_singles(data, root):
    """Keep the original fixture reference separate from the published fixture index."""
    provenance = data.get('meta', {}).get('provenance', {})
    coverage = provenance.get('coverage', {})
    reviewed = coverage.get('reviewed_team_singles', {})
    path = root/'data'/'reviewed-team-singles.json'
    if not reviewed and not path.exists():
        return
    if not reviewed or not path.exists() or reviewed != json.loads(path.read_bytes()):
        raise ValueError('Reviewed singles differ from the documented scope')
    matches = {r['id']: r for r in data['matches']}
    fixtures = {r['id'] for r in data['fixtures']}
    for fid, spec in reviewed.items():
        if ('ttscore-game-'+fid in fixtures or 'ttscore-team-game-'+spec['excluded_row'] in matches
                or not any(i.get('game') == fid and i.get('event') == spec['event']
                           and i.get('reason') == spec['reason'] for i in coverage.get('issues', []))):
            raise ValueError(f'Fixture {fid} needs a new review')
        for kind in ('sheet', 'schedule'):
            if provenance['requests'][spec[kind]]['sha256'] != spec[kind+'_sha256']:
                raise ValueError(f'Fixture {fid} evidence changed')
        for ident in spec['matches']:
            row = matches.get(ident)
            if (not row or row.get('fixture_id') or row.get('reviewed_fixture')
                    or row['status'] != 'completed' or row['event_id'] != 'ttscore-'+spec['event']
                    or row['source_id'] != spec['sheet']
                    or row['source_url'] != f'https://app.ttscore.io/game-team.php?game={fid}&customer=24'):
                raise ValueError(f'Invalid reviewed singles reference {ident}')
            row['reviewed_fixture'] = fid


def club_players(data):
    """Who played team matches for each club: {club id: [[event id, player id, played, won]]}.

    Counts completed singles that belong to a team fixture, with the club taken from
    the match sheet. Club pages need them without loading every player's matches.
    """
    from collections import defaultdict
    counts = defaultdict(lambda: [0, 0])
    for m in data.get('matches', []):
        if m['status'] != 'completed' or not (m.get('fixture_id') or m.get('reviewed_fixture')):
            continue
        for player, club in ((m['player1_id'], m.get('club1_id')), (m['player2_id'], m.get('club2_id'))):
            if club:
                row = counts[club, m['event_id'], player]
                row[0] += 1
                row[1] += m.get('winner_id') == player
    table = defaultdict(list)
    for (club, event, player), (played, won) in sorted(counts.items()):
        table[club].append([event, player, played, won])
    return dict(table)


DIGEST_DAYS = 7
DIGEST_ROWS = 3
DIGEST_LIST_ROWS = 2  # best wins put forward for each ranking list
# A game that ran past this many points is taken for a typing error at the source
# (one sheet reads 83–85) and is not put forward as a highlight. Its match page shows it as recorded.
DIGEST_GAME_LIMIT = 50
ISO_DAY = re.compile(r'\d{4}-\d{2}-\d{2}')


def plausible_game(game):
    """Whether a game score can stand as a highlight: two whole numbers, won at 11 or
    more, two clear, exactly two once past 11, and within DIGEST_GAME_LIMIT."""
    if not isinstance(game, (list, tuple)) or len(game) != 2 or any(type(v) is not int for v in game):
        return False
    high, low = max(game), min(game)
    return 11 <= high <= DIGEST_GAME_LIMIT and low >= 0 and high-low >= 2 and (high == 11 or high-low == 2)


def latest_days(data):
    """Each athlete's latest match day and each club's latest fixture day.

    The home page shows them for the athletes and clubs a visitor follows. That list
    lives in the visitor's browser only, and the hosted page holds no results, so the
    build carries this summary for everyone: asking the host for a followed athlete's
    own file would tell it who is followed.

    players  {id: [date, wins, defeats, event]} from completed singles
    clubs    {id: [date, wins, defeats, draws, event]} from completed fixtures

    The counts are of that one day, so they need no order within it. `event` is the
    competition's id, or '' when the day spans more than one. A row that does not fit
    (no date, no winner among its two players, no score) is left out, never guessed.
    """
    books = {'players': {}, 'clubs': {}}

    def count(kind, ident, day, column, event, width):
        row = books[kind].get(ident)
        if row is None or day > row[0]:
            row = books[kind][ident] = [day, [0] * width, set()]
        if day == row[0]:
            row[1][column] += 1
            row[2].add(event if isinstance(event, str) else '')

    def held(row):
        day = row.get('date')
        return row.get('status') == 'completed' and isinstance(day, str) and bool(ISO_DAY.fullmatch(day))

    named = lambda ident: isinstance(ident, str) and bool(ident)
    for m in data.get('matches', []):
        first, second = m.get('player1_id'), m.get('player2_id')
        if held(m) and named(first) and named(second) and first != second and m.get('winner_id') in (first, second):
            for player in (first, second):
                count('players', player, m['date'], 0 if m['winner_id'] == player else 1, m.get('event_id'), 2)
    for f in data.get('fixtures', []):
        home, away = f.get('home_club_id'), f.get('away_club_id')
        scores = (f.get('home_score'), f.get('away_score'))
        if not held(f) or home == away or not all(type(v) is int and v >= 0 for v in scores):
            continue
        # A fixture with one side unnamed still counts for the side that is named.
        for club, mine, theirs in ((home, scores[0], scores[1]), (away, scores[1], scores[0])):
            if named(club):
                count('clubs', club, f['date'], 0 if mine > theirs else 1 if mine < theirs else 2, f.get('event_id'), 3)
    return {kind: {ident: [day, *counts, next(iter(events)) if len(events) == 1 else '']
                   for ident, (day, counts, events) in sorted(book.items())}
            for kind, book in books.items()}


def weekly_digest(data, context=None, days=DIGEST_DAYS, limit=DIGEST_ROWS, per_list=DIGEST_LIST_ROWS):
    """Highlights of the latest week of play, for the home page.

    The week is the seven days that end on the newest completed singles match, so the
    same data always gives the same digest; the build never reads the clock. A row
    that does not fit (no date, no winner among its two players) is left out, never
    guessed. Three lists:

    best_wins  wins over an opponent placed higher in the official ranking in force
               on the match day (see match_ranks): the `per_list` best of each
               ranking list, by the opponent's position, with no athlete and no
               opponent twice. Each list is taken on its own, because a position
               among 500 and one among 2,000 do not compare. The opponent is carried
               as a position only: a list of notable wins must not double as a list
               of notable defeats.
    closest    the `limit` matches that went to the final game and ran longest in
               it, by the points of that game, then of the whole match.
    most_wins  the `limit` athletes with the most wins in the week, two at least,
               ordered by wins, losses, games difference and points difference.

    Ties end on the match or player id, so the order never depends on the input order.
    Returns None when there is no dated completed single.
    """
    from collections import defaultdict
    from datetime import date, timedelta
    played = []
    for m in data.get('matches', []):
        day, first, second = m.get('date'), m.get('player1_id'), m.get('player2_id')
        if (m.get('status') != 'completed' or not isinstance(day, str) or not ISO_DAY.fullmatch(day)
                or not isinstance(first, str) or not isinstance(second, str) or not first or not second
                or first == second or m.get('winner_id') not in (first, second)):
            continue
        try:
            played.append((date.fromisoformat(day), m))
        except ValueError:
            continue
    if not played:
        return None
    end = max(day for day, _ in played)
    start = end-timedelta(days=days-1)
    context = context or {}
    count, players, events = 0, set(), set()
    tally = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # won, lost, games for and against, points for and against
    wins, close = [], []
    for day, m in played:
        if day < start:
            continue
        winner, flip = m['winner_id'], m['winner_id'] == m['player2_id']
        loser = m['player1_id'] if flip else m['player2_id']
        count += 1
        players.update((winner, loser))
        if m.get('event_id'):
            events.add(m['event_id'])
        # Scores and games are turned to the winner's side.
        scores = [m.get('score2'), m.get('score1')] if flip else [m.get('score1'), m.get('score2')]
        scored = all(type(v) is int and v >= 0 for v in scores)
        games = m.get('games')
        games = [list(reversed(g)) if flip else list(g) for g in games] if isinstance(games, list) and all(plausible_game(g) for g in games) else []
        # A game list that does not tell the same result as the score is not used.
        if not scored or [sum(a > b for a, b in games), sum(b > a for a, b in games)] != scores:
            games = []
        for player, won in ((winner, True), (loser, False)):
            row = tally[player]
            row[0 if won else 1] += 1
            if scored:
                row[2] += scores[0 if won else 1]
                row[3] += scores[1 if won else 0]
            for mine, theirs in games:
                row[4] += mine if won else theirs
                row[5] += theirs if won else mine
        shown = {'event': m.get('event_id'), **({'score': scores} if scored else {})}
        entry = context.get(m.get('id'))
        if entry:
            _, category, one, two = entry
            mine, theirs = (two, one) if flip else (one, two)
            if type(mine) is int and type(theirs) is int and 0 < theirs < mine:
                key = (str(category), theirs, -mine, -day.toordinal(), str(m.get('id')))
                wins.append((key, winner, loser, {'player': winner, 'position': mine, 'beaten': theirs, 'category': category, **shown}))
        if games and len(games) == (m.get('best_of') or 5):
            key = (-sum(games[-1]), -sum(map(sum, games)), -day.toordinal(), str(m.get('id')))
            close.append((key, {'winner': winner, 'loser': loser, **shown, 'games': games}))
    best, seen = [], defaultdict(lambda: (set(), set()))
    for key, winner, loser, row in sorted(wins, key=lambda item: item[0]):
        winners, losers = seen[key[0]]
        if len(winners) < per_list and winner not in winners and loser not in losers:
            winners.add(winner)
            losers.add(loser)
            best.append(row)
    most = sorted(((player, row) for player, row in tally.items() if row[0] >= 2),
                  key=lambda item: (-item[1][0], item[1][1], item[1][3]-item[1][2], item[1][5]-item[1][4], item[0]))
    return {'from': start.isoformat(), 'to': end.isoformat(), 'matches': count, 'events': len(events), 'players': len(players),
            'best_wins': best,
            'closest': [row for _, row in sorted(close, key=lambda item: item[0])[:limit]],
            'most_wins': [{'player': player, 'won': row[0], 'lost': row[1], 'games': [row[2], row[3]]} for player, row in most[:limit]]}


RECORDS_FORMAT = 'records-v1'
RECORD_ROWS = 10  # a list of records aims at this many places
RECORD_CAP = 20   # and never holds more rows: a tie that would pass it is left out whole
RECORD_DAY = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')  # ISO_DAY of src/app.js, which knows ASCII digits only


def match_days(done, ident):
    """An athlete's match days, oldest first: matchDays of src/app.js, in Python.

    `done` holds the athlete's completed singles. The source gives a match's date
    but not its time, so a day is its wins and its defeats and nothing here depends
    on the order within it. A result without a usable date cannot be placed on a
    day and is left out. The two must stay alike: tests/form-days.json is read by
    the tests of both.
    """
    days = {}
    for m in done:
        day = m.get('date')
        if not isinstance(day, str) or not RECORD_DAY.fullmatch(day):
            continue
        row = days.setdefault(day, {'date': day, 'won': 0, 'lost': 0})
        row['won' if m.get('winner_id') == ident else 'lost'] += 1
    return [days[day] for day in sorted(days)]


def unbeaten_runs(days):
    """The runs of days without a defeat, oldest first: unbeatenRuns of src/app.js, in Python."""
    runs, run = [], None
    for day in days:
        if day['lost']:
            run = None
            continue
        if run is None:
            run = {'from': day['date'], 'days': 0, 'won': 0}
            runs.append(run)
        run['days'] += 1
        run['won'] += day['won']
        run['to'] = day['date']
    return runs


def best_run(runs):
    """The run a profile calls the longest in the archive (formPanel in src/app.js):
    the most days, then the most wins, then the more recent. None until it holds two
    wins: one win alone is no run."""
    best = max(runs, key=lambda run: (run['days'], run['won'], run['from']), default=None)
    return best if best and best['won'] > 1 else None


PERFECT_WINS = 10  # an unbeaten season is listed from this many wins; the page's note (rec_perfect_note in src/app.js) says so


def career_and_unbeaten(played, season_of):
    """The career and unbeaten-season lists of record_tables, before places are given.

    `played` holds each athlete's completed singles as record_tables gathers them: only
    rows with a winner among their two players, whatever their score says. `season_of`
    gives a competition's season. Returns (career, unbeaten, newest):

    career    every win the archive holds, all seasons together, and those of a competition
              without a season too: [((wins,), [player, wins])]
    unbeaten  {season: [((wins,), [player, season, wins])]}, and under '' every season
              together: the seasons in which an athlete won every completed singles match
              they played, from PERFECT_WINS wins up. The season is the competition's, as in
              the wins list. A result of a competition without a season is in no season, so
              it neither adds a win to one nor ends one.
    newest    the newest season that holds a result, or None.

    `newest` is the season the page calls not over, so its unbeaten athletes are marked
    "so far". It is read from the results, never from the clock or a competition's
    end_date. The source's end dates do not always cover the results: in 2023-24, results
    are dated after the end of every competition of the season, so a rule from end dates
    would have called that season over while its results were still coming in. The newest
    season is never over too early: in the nine seasons up to 2026-27, no season had a
    result dated after the next season's first. A competition that is only scheduled
    holds no result, so it cannot take the mark from the season still being played.
    The cost is that a finished season stays "so far" through the summer, until the next
    season's first result arrives.

    Within a list the order is by player id, then the newer season, so that top_places
    keeps ties in that order whatever the order of the input.
    """
    career, unbeaten, seasons = [], {'': []}, set()
    for player in sorted(played):
        tally = {}  # season -> [won, lost]
        for m in played[player]:
            event = m.get('event_id')
            season = season_of.get(event) if isinstance(event, str) else None
            if season:
                tally.setdefault(season, [0, 0])[0 if m.get('winner_id') == player else 1] += 1
        seasons.update(tally)
        won = sum(m.get('winner_id') == player for m in played[player])
        if won:
            career.append(((won,), [player, won]))
        for season in sorted(tally, reverse=True):
            wins, lost = tally[season]
            if not lost and wins >= PERFECT_WINS:
                row = ((wins,), [player, season, wins])
                unbeaten.setdefault(season, []).append(row)
                unbeaten[''].append(row)
    return career, unbeaten, max(seasons, default=None)


def top_places(scored, rows=RECORD_ROWS, cap=RECORD_CAP):
    """Give places to the rows of one list of records: [(value, row)] -> [[place, *row]].

    The larger value is the better, and rows of equal value share a place. A list
    holds whole ties only: it takes the places up to `rows` and ends before a tie
    that would carry it past `cap` rows, so nobody is left out by an order that
    means nothing. Within a tie the rows keep the order they came in.
    """
    from itertools import groupby
    listed, place = [], 1
    for _, tied in groupby(sorted(scored, key=lambda item: item[0], reverse=True), key=lambda item: item[0]):
        tied = [row for _, row in tied]
        if place > rows or len(listed)+len(tied) > cap:
            break
        listed += [[place, *row] for row in tied]
        place += len(tied)
    return listed


def record_tables(data, rows=RECORD_ROWS, cap=RECORD_CAP):
    """The lists of the records page: the best and the most among completed singles.

    Every list is of athletes and of what they won. No opponent is carried and
    nothing counts defeats: a list of wins must not double as a list of defeats.

    wins       most singles wins in one season, the season being the competition's:
               [place, player, season, wins]
    runs       each athlete's longest run of match days without a defeat, exactly as
               the profile's form panel gives it (match_days, unbeaten_runs and
               best_run above): [place, player, days, wins, from, to]. A run can
               span seasons, so it is listed for the whole archive only.
    deciders   most wins in matches that went to the final game, by the profile's
               rule (the two scores add up to best_of): [place, player, wins]
    comebacks  most best-of-five matches won 3-2 after losing the first two games:
               [place, player, wins]
    career     most singles wins in the whole archive, for the whole archive only:
               [place, player, wins]
    perfect    the seasons an athlete won every completed singles match they played,
               from PERFECT_WINS wins, ranked by wins: [place, player, season, wins]

    `ongoing` names the newest season that holds a result, which the page marks "so
    far" (career_and_unbeaten says why); it is left out when no result has a season.

    `tables['']` covers the whole archive and `tables[season]` one season of it.
    `seasons` names the seasons that have a list, newest first. Places and ties are
    as top_places gives them; within a tie the order is by player id, then the newer
    season, so the same data always gives the same lists. A row that does not fit
    (not completed, no winner among its two players, a score or a game list that
    does not tell the result) is left out of what it cannot tell, never guessed.
    Returns None when no list has a row.
    """
    from collections import Counter, defaultdict
    named = lambda ident: isinstance(ident, str) and bool(ident)
    season_of = {e.get('id'): e.get('season') for e in data.get('events', []) if named(e.get('id')) and named(e.get('season'))}
    played = defaultdict(list)
    counts = {kind: defaultdict(Counter) for kind in ('wins', 'deciders', 'comebacks')}  # kind -> season or '' -> player
    for m in data.get('matches', []):
        first, second, winner = m.get('player1_id'), m.get('player2_id'), m.get('winner_id')
        if m.get('status') != 'completed' or not named(first) or not named(second) or first == second or winner not in (first, second):
            continue
        played[first].append(m)
        played[second].append(m)
        event = m.get('event_id')
        season = season_of.get(event) if named(event) else None
        scopes = ('', season) if season else ('',)
        if season:
            counts['wins'][season][winner] += 1
        # Scores and games are turned to the winner's side.
        flip = winner == second
        mine, theirs = (m.get('score2'), m.get('score1')) if flip else (m.get('score1'), m.get('score2'))
        length = m.get('best_of') or 5
        if type(mine) is not int or type(theirs) is not int or type(length) is not int or not mine > theirs >= 0 or mine+theirs != length:
            continue
        for scope in scopes:
            counts['deciders'][scope][winner] += 1
        games = m.get('games')
        if length != 5 or not isinstance(games, list) or len(games) != 5:
            continue
        if not all(isinstance(g, (list, tuple)) and len(g) == 2 and all(type(v) is int for v in g) and g[0] != g[1] for g in games):
            continue
        won = [(g[1] > g[0]) if flip else (g[0] > g[1]) for g in games]
        # A game list that does not tell the same result as the score is not used.
        if [sum(won), 5-sum(won)] == [mine, theirs] and not won[0] and not won[1]:
            for scope in scopes:
                counts['comebacks'][scope][winner] += 1

    def most(kind, scope):
        return top_places([((n,), [player, n]) for player, n in sorted(counts[kind][scope].items())], rows, cap)

    runs = []
    for player in sorted(played):
        run = best_run(unbeaten_runs(match_days(played[player], player)))
        if run:
            runs.append(((run['days'], run['won']), [player, run['days'], run['won'], run['from'], run['to']]))
    by_season = {season: [((n,), [player, season, n]) for player, n in sorted(counts['wins'][season].items())]
                 for season in sorted(counts['wins'], reverse=True)}
    # One athlete's seasons stay newest first within a tie: the stable sort keeps the order built here.
    everywhere = sorted((item for scored in by_season.values() for item in scored), key=lambda item: item[1][0])
    whole = {'wins': top_places(everywhere, rows, cap), 'runs': top_places(runs, rows, cap),
             'deciders': most('deciders', ''), 'comebacks': most('comebacks', '')}
    career, unbeaten, newest = career_and_unbeaten(played, season_of)
    whole.update(career=top_places(career, rows, cap), perfect=top_places(unbeaten[''], rows, cap))
    tables = {'': {kind: listed for kind, listed in whole.items() if listed}}
    for season, scored in by_season.items():
        one = {'wins': top_places(scored, rows, cap), 'deciders': most('deciders', season), 'comebacks': most('comebacks', season)}
        one['perfect'] = top_places(unbeaten.get(season, []), rows, cap)
        if any(one.values()):
            tables[season] = {kind: listed for kind, listed in one.items() if listed}
    seasons = [season for season in tables if season]
    if not tables[''] and not seasons:
        return None
    return {'format': RECORDS_FORMAT, 'seasons': seasons, 'tables': tables, **({'ongoing': newest} if newest else {})}


NUMBERS_MIN_GAMES = 1000   # a scope with fewer games gives no figures
NUMBERS_MIN_MATCHES = 100  # and a best-of-five figure needs at least this many such matches


def archive_numbers(data, min_games=NUMBERS_MIN_GAMES, min_matches=NUMBERS_MIN_MATCHES):
    """The records page's "archive in numbers": counts over completed singles, with no names.

    A match counts when it is completed, its two players are named, its winner is
    one of them and holds the larger score, and its game list tells the same result
    as the score. Each of its games then counts if it can stand as a score
    (plausible_game: a game above DIGEST_GAME_LIMIT points, as one sheet's 83–85, is
    a typing error at the source); a game that cannot is left out of the games and
    points, and its match still counts for its result.

    games          the games counted
    points         the points of those games
    past_ten       those of them that went past 10–10
    best_of_five   [3–0, 3–1, 3–2]: best-of-five matches by their result
    from_two_down  [turned, led]: best-of-five matches in which one side won the
                   first two games, and how many of them the other side won

    Counts only: the page works out the shares. `numbers['']` covers the whole
    archive and `numbers[season]` one season, the competition's, newest first. A
    scope with fewer than `min_games` games is left out, and so is a best-of-five
    figure over fewer than `min_matches` matches, so the page never gives a share
    of a handful. A row that does not fit is left out, never guessed. Returns None
    when no scope is left.
    """
    from collections import defaultdict
    named = lambda ident: isinstance(ident, str) and bool(ident)
    season_of = {e.get('id'): e.get('season') for e in data.get('events', []) if named(e.get('id')) and named(e.get('season'))}
    tally = defaultdict(lambda: {'games': 0, 'points': 0, 'past_ten': 0, 'best_of_five': [0, 0, 0], 'from_two_down': [0, 0]})
    for m in data.get('matches', []):
        first, second, winner = m.get('player1_id'), m.get('player2_id'), m.get('winner_id')
        if m.get('status') != 'completed' or not named(first) or not named(second) or first == second or winner not in (first, second):
            continue
        scores, games, length = [m.get('score1'), m.get('score2')], m.get('games'), m.get('best_of') or 5
        if not all(type(v) is int and v >= 0 for v in scores) or scores[0] == scores[1] or (winner == first) != (scores[0] > scores[1]):
            continue
        if not isinstance(games, list) or not games:
            continue
        if not all(isinstance(g, (list, tuple)) and len(g) == 2 and all(type(v) is int for v in g) and g[0] != g[1] for g in games):
            continue
        # A game list that does not tell the same result as the score is not used.
        if [sum(a > b for a, b in games), sum(b > a for a, b in games)] != scores:
            continue
        event = m.get('event_id')
        season = season_of.get(event) if named(event) else None
        for scope in ('', season) if season else ('',):
            row = tally[scope]
            for game in games:
                if plausible_game(game):
                    row['games'] += 1
                    row['points'] += sum(game)
                    row['past_ten'] += min(game) >= 10
            if length == 5 and max(scores) == 3:
                row['best_of_five'][min(scores)] += 1
                if (games[0][0] > games[0][1]) == (games[1][0] > games[1][1]):
                    row['from_two_down'][1] += 1
                    row['from_two_down'][0] += (games[0][0] > games[0][1]) != (scores[0] > scores[1])
    numbers = {}
    for scope in [''] + sorted((scope for scope in tally if scope), reverse=True):
        row = tally.get(scope)
        if row is None:
            continue
        if row['games'] < min_games:
            continue
        if sum(row['best_of_five']) < min_matches:
            del row['best_of_five']
        if row['from_two_down'][1] < min_matches:
            del row['from_two_down']
        numbers[scope] = row
    return numbers or None


def write_records(records, dist):
    """Write the records page's lists as one file for the hosted page: {route id: path}.

    `#records` and each `#records/<season>` load the same file, so every route id is
    given the one path. The file is shaped like a result file with no results, which
    is what the page's loader takes, and named by its content like the others.
    """
    body = json.dumps({'matches': [], 'doubles': [], 'fixtures': [], 'records': records}, ensure_ascii=False, separators=(',', ':'))+'\n'
    name = 'records-'+hashlib.sha256(body.encode()).hexdigest()[:24]+'.json'
    folder = dist/'records'
    folder.mkdir(exist_ok=True)
    (folder/name).write_text(body, encoding='utf-8')
    return {scope: 'records/'+name for scope in records['tables']}


def ranking_reigns(data, rows=RECORD_ROWS, cap=RECORD_CAP):
    """The longest reigns at number one of the official ranking lists, for the records page.

    A category's lists are the dates it has rows for, oldest first. They do not come out at
    even intervals, so a reign is counted in lists, never in weeks or months. An athlete
    reigns while they are first on consecutive lists of one category: a list of the category
    on which they are not first ends it, whoever is first there and even if no row says who.
    Athletes level at first on a list both hold it. An athlete is listed once per category,
    with the longest of their reigns there (the newer of two as long); the categories are
    views of one ranking, so one athlete can head several of them at once and be listed for each.

    Row: [place, player, category, lists, from, to, still], `still` being True when the
    reign runs to the category's own newest list. That list is live (the source keeps
    changing it under one date: import_rankings --follow-latest), so the page says "on the
    newest list", never "today". The positions are those of the Rankings page; no club is
    carried, as a past list gives an athlete's present club and must not date one.

    A row without a named category and an ISO date is on no list. One that is, but has no
    named player or a rank that is not a whole number >= 1, still makes its list one of the
    category's (so a reign never runs across it silently) and puts no one first. The same
    athlete, category and date given twice is one row, first if any of them says so. Places
    and ties are as top_places gives them; within a tie the order is by player id, then
    category, so the same data in any order give the same list. Returns [] when no list
    has anyone first.
    """
    from collections import defaultdict
    named = lambda value: isinstance(value, str) and bool(value)
    dates, first = defaultdict(set), defaultdict(set)
    for row in data.get('rankings') or []:
        if not isinstance(row, dict):
            continue
        category, day, player, rank = row.get('category'), row.get('date'), row.get('player_id'), row.get('rank')
        if not named(category) or not isinstance(day, str) or not RECORD_DAY.fullmatch(day):
            continue
        dates[category].add(day)
        if named(player) and type(rank) is int and rank == 1:
            first[category, day].add(player)
    longest = {}  # (player, category) -> (lists, from, to, still)
    for category in sorted(dates):
        published = sorted(dates[category])
        reigning = {}  # player -> (lists, from) of the reign that reaches this list
        for day in published:
            reigning = {player: (reigning[player][0]+1, reigning[player][1]) if player in reigning else (1, day)
                        for player in first.get((category, day), ())}
            for player, (lists, start) in reigning.items():
                held = longest.get((player, category))
                if held is None or (lists, start) > held[:2]:
                    longest[player, category] = (lists, start, day, day == published[-1])
    scored = [((lists,), [player, category, lists, start, end, still])
              for (player, category), (lists, start, end, still) in sorted(longest.items())]
    return top_places(scored, rows, cap)


def with_record(records, key, rows):
    """Add a list of the whole archive to the records object as an optional key.

    An older page reads only the keys it knows and passes the new one over, so the format
    stays RECORDS_FORMAT. A list with no row adds nothing. When record_tables found nothing
    to list, the object is made around the new list, with an empty whole-archive table, so
    the file is still written and the #records route still loads it (see write_records).
    """
    if not rows:
        return records
    return {**(records or {'format': RECORDS_FORMAT, 'seasons': [], 'tables': {'': {}}}), key: rows}
FIXTURE_GROUP = re.compile(r'[?&]group=([0-9]+)')  # fixtureGroup of src/app.js: the source's group in a fixture's address


def unbeaten_teams(data, rows=RECORD_ROWS, cap=RECORD_CAP):
    """Teams that went through a league group without a defeat, by wins: {'' or season: list}.

    The numbers are the source's own table (data['standings'], see standings.py); a
    row is [place, club, team, competition, category, season, wins]. It names a club
    and a team as the table gives them, never an athlete. Defeats are not counted
    here, only their absence.

    A group is finished when its competition's end date is on or before the newest
    dated fixture in the archive and before the day each row of its table was read
    (`as_of`): the archive's results reach the end, and the table was read after it.
    The clock is never read. A team is listed when its row has wins, no defeat and
    no Disq, and the completed fixtures the archive holds for its club in that group
    give the same wins and nothing else. Fixtures carry clubs, not teams, so a club
    with two teams in one group cannot be checked; neither can a club whose fixtures
    in the group are missing, unfinished or unreadable. A row that cannot be checked
    or does not add up is left out, never guessed.

    `''` covers the whole archive and a season the groups of its competitions; a
    competition without a usable season counts for the whole archive only. Places
    and ties are as top_places gives them; within a tie the order is the newer
    season, then competition, group and the table's slot, so the same data always
    gives the same lists. Returns {} when no team qualifies.
    """
    from collections import defaultdict
    named = lambda value: isinstance(value, str) and bool(value)
    count = lambda value: type(value) is int and value >= 0
    day = lambda value: isinstance(value, str) and bool(RECORD_DAY.fullmatch(value))
    events = {e.get('id'): e for e in data.get('events', []) if isinstance(e, dict) and named(e.get('id'))}
    fixtures = [f for f in data.get('fixtures', []) if isinstance(f, dict)]
    newest = max((f['date'] for f in fixtures if f.get('status') == 'completed' and day(f.get('date'))), default='')
    # Per competition, group and club: fixtures won, fixtures not won, fixtures that cannot be read.
    tally = defaultdict(lambda: [0, 0, 0])
    for f in fixtures:
        found = FIXTURE_GROUP.search(f.get('source_url') or '') if isinstance(f.get('source_url'), str) else None
        event, sides = f.get('event_id'), (f.get('home_club_id'), f.get('away_club_id'))
        if not found or not named(event):
            continue
        scores = (f.get('home_score'), f.get('away_score'))
        readable = f.get('status') == 'completed' and all(map(named, sides)) and sides[0] != sides[1] and all(map(count, scores))
        for club, mine, theirs in ((sides[0], *scores), (sides[1], *scores[::-1])):
            if named(club):
                tally[(event, found[1], club)][0 if readable and mine > theirs else 1 if readable else 2] += 1
    groups = defaultdict(list)
    for row in data.get('standings', []):
        if isinstance(row, dict) and named(row.get('event_id')) and named(row.get('group_id')) and row['group_id'].isascii() and row['group_id'].isdigit():
            groups[(row['event_id'], row['group_id'])].append(row)
    scored = defaultdict(list)
    for (event, group), table in groups.items():
        end = events.get(event, {}).get('end_date')
        if not day(end) or not day(newest) or end > newest or not all(day(r.get('as_of')) and r['as_of'] > end for r in table):
            continue
        clubs = [r.get('club_id') for r in table]
        season = events[event].get('season')
        season = season if named(season) else ''
        for row in table:
            club, wins = row.get('club_id'), row.get('wins')
            if (not named(club) or clubs.count(club) != 1 or not named(row.get('team_name')) or not named(row.get('category'))
                    or type(wins) is not int or wins < 1 or row.get('losses') != 0 or row.get('disqualified') != 0
                    or type(row['losses']) is not int or type(row['disqualified']) is not int):
                continue
            if tally.get((event, group, club)) != [wins, 0, 0]:
                continue
            slot = row.get('slot') if type(row.get('slot')) is int else 0
            order = (season, event, -int(group), -slot)
            item = (order, ((wins,), [club, row['team_name'], event, row['category'], season, wins]))
            scored[''].append(item)
            if season:
                scored[season].append(item)
    # top_places keeps the order of a tie as given: newest season first, then the rest as above.
    ordered = {scope: [entry for _, entry in sorted(items, key=lambda item: item[0], reverse=True)] for scope, items in scored.items()}
    lists = {scope: top_places(items, rows, cap) for scope, items in sorted(ordered.items())}
    return {scope: listed for scope, listed in lists.items() if listed}


def add_unbeaten_teams(records, data, rows=RECORD_ROWS, cap=RECORD_CAP):
    """The records object with the unbeaten league teams added as the optional key
    'unbeaten_teams' of each table. A season with no other list gets a table, so it
    has a page; `seasons` stays newest first and `tables` starts with the whole
    archive. Records without such a team come back as they are, None included."""
    lists = unbeaten_teams(data, rows, cap)
    if not lists:
        return records
    records = records or {'format': RECORDS_FORMAT, 'seasons': [], 'tables': {'': {}}}
    tables = {scope: dict(kinds) for scope, kinds in records['tables'].items()}
    tables.setdefault('', {})
    for scope, listed in lists.items():
        tables.setdefault(scope, {})['unbeaten_teams'] = listed
    seasons = sorted((scope for scope in tables if scope), reverse=True)
    return {**records, 'seasons': seasons, 'tables': {scope: tables[scope] for scope in ['', *seasons]}}


WINNER_WINS = 2              # played wins in the draw below which nobody is named its winner
WINNER_WINS_AFTER_ISSUE = 3  # and where the source records a walkover or a fault in that competition's knockout


def unfinished_events(data):
    """The competitions that were not over at the last source check."""
    coverage = ((data.get('meta') or {}).get('provenance') or {}).get('coverage') or {}
    batch = coverage.get('batch') or {}
    unfinished = {'ttscore-' + str(e.get('event')) for e in batch.get('deferred') or [] if isinstance(e, dict)}
    for ident, record in (coverage.get('events') or {}).items():
        if isinstance(record, dict) and record.get('scope') == 'available_results':
            unfinished.add('ttscore-' + str(ident))
    as_of = batch.get('as_of') or ''
    for event in data.get('events') or []:
        end = event.get('end_date') or event.get('start_date') or ''
        if isinstance(as_of, str) and isinstance(end, str) and RECORD_DAY.fullmatch(as_of) and RECORD_DAY.fullmatch(end) and end > as_of:
            unfinished.add(event.get('id'))
    return unfinished


def draw_winners(data, wins=WINNER_WINS, after_issue=WINNER_WINS_AFTER_ISSUE):
    """The winner of each individual knockout draw, worked out from its results.

    The archive keeps no round and no placing for a knockout match, and a draw plays out
    every placing, so the final cannot be picked out. A winner is named only where the
    results leave no other reading:

    - the draw is one competition's completed knockout singles in one category, with
      the singles of team sheets left out;
    - exactly one athlete in it has no defeat, and that athlete also has the most wins
      of the draw and played on its last day;
    - the draw holds at least one match fewer than it has athletes;
    - the competition was over at the last source check (unfinished_events), so a name
      cannot appear and then change;
    - that athlete has at least `wins` played wins in the draw, and `after_issue` where
      the source records a walkover or a fault in that competition's knockout.

    The last rule is there for what the archive cannot see. It holds played results
    only: an athlete who reached the final on a bye and a walkover, or whose final was
    never played, is not in the draw at all, and the finalist who did play would be
    its only athlete without a defeat. Checked against the source's own bracket pages
    (2026-12-19): with one win enough, two draws named a finalist whose final was
    never played; from two wins all 579 names that could be compared agreed with the
    source's.

    A draw with a result that cannot be read (a missing winner, athlete or day) names
    nobody, and so does every other case. Rows are [event, category, athlete, club]:
    the club is the one on the winner's own match sheets in that draw ('' when they
    differ or are blank), never a ranking list's. Sorted by competition and category.
    It must not raise: the build runs in the unattended weekly update.
    """
    from collections import Counter, defaultdict
    try:
        coverage = ((data.get('meta') or {}).get('provenance') or {}).get('coverage') or {}
        flagged = {'ttscore-' + str(i.get('event')) for i in coverage.get('issues') or []
                   if isinstance(i, dict) and i.get('phase') == 'knockout'}
        unfinished = unfinished_events(data)
        draws, unreadable = defaultdict(list), set()
        for m in data.get('matches') or []:
            if (not isinstance(m, dict) or m.get('status') != 'completed' or m.get('phase') != 'knockout'
                    or m.get('fixture_id') or m.get('reviewed_fixture')
                    or str(m.get('id') or '').startswith('ttscore-team-game-')):
                continue
            key = (m.get('event_id'), m.get('category'))
            if not all(isinstance(v, str) and v for v in key):
                continue
            pair = (m.get('player1_id'), m.get('player2_id'))
            day = m.get('date')
            if (not all(isinstance(v, str) and v for v in pair) or pair[0] == pair[1] or m.get('winner_id') not in pair
                    or not isinstance(day, str) or not RECORD_DAY.fullmatch(day)):
                unreadable.add(key)
                continue
            draws[key].append(m)
        rows = []
        for key in sorted(draws):
            event, category = key
            if key in unreadable or event in unfinished:
                continue
            won, lost, last, clubs = Counter(), Counter(), {}, defaultdict(set)
            for m in draws[key]:
                first, second = m['player1_id'], m['player2_id']
                winner = m['winner_id']
                won[winner] += 1
                lost[second if winner == first else first] += 1
                for ident, club in ((first, m.get('club1_id')), (second, m.get('club2_id'))):
                    last[ident] = max(last.get(ident, ''), m['date'])
                    clubs[ident].add(club if isinstance(club, str) else '')
            unbeaten = [ident for ident in last if not lost[ident]]
            if len(unbeaten) != 1 or len(draws[key]) < len(last) - 1:
                continue
            athlete = unbeaten[0]
            if won[athlete] < max(won.values()) or last[athlete] < max(last.values()):
                continue
            if won[athlete] < (after_issue if event in flagged else wins):
                continue
            club = next(iter(clubs[athlete])) if len(clubs[athlete]) == 1 else ''
            rows.append([event, category, athlete, club])
        return rows
    except Exception:  # a list the page can do without must never stop the weekly build
        return []


def title_places(winners, rows=RECORD_ROWS, cap=RECORD_CAP):
    """The athletes with the most draws won, as [place, athlete, draws] (see draw_winners)."""
    from collections import Counter
    count = Counter(row[2] for row in winners or [] if isinstance(row, list) and len(row) > 2 and isinstance(row[2], str))
    return top_places([(n, [ident, n]) for ident, n in sorted(count.items())], rows, cap)


def partition_results(data, dist, context=None, squads=None):
    """Build static route files; shared rows are copied, never inferred or aggregated."""
    from collections import defaultdict
    groups = {kind:defaultdict(lambda: {'matches':[], 'doubles':[], 'fixtures':[]})
              for kind in ('event','club')}
    # Ranking history is too large for the main page: each player's file carries
    # their snapshots, and each past snapshot date gets its own file.
    for kind in ('player','ranking'):
        groups[kind] = defaultdict(lambda: {'matches':[], 'doubles':[], 'fixtures':[], 'rankings':[]})
    for row in data.get('rankings',[]):
        groups['player'][row['player_id']]['rankings'].append(row)
        groups['ranking'][row['date']]['rankings'].append(row)
    for kind in ('matches','doubles','fixtures'):
        for row in data.get(kind,[]):
            groups['event'][row['event_id']][kind].append(row)
            if kind == 'matches':
                for ident in (row['player1_id'], row['player2_id']):
                    groups['player'][ident][kind].append(row)
            elif kind == 'doubles':
                for field in ('player1_id','partner1_id','player2_id','partner2_id'):
                    if row.get(field):groups['player'][row[field]][kind].append(row)
            else:
                for ident in (row['home_club_id'], row['away_club_id']):
                    groups['club'][ident][kind].append(row)
    # A player's file also carries the ranking positions for their own matches.
    for ident, records in groups['player'].items():
        packed = pack_match_ranks(context or {}, [m['id'] for m in records['matches']])
        if packed['rows']:records['match_ranks'] = packed
    # Only league files gain the key, so every other event file keeps its bytes.
    by_group = defaultdict(list)
    for row in data.get('standings',[]):
        groups['event'][row['event_id']].setdefault('standings',[]).append(row)
        by_group[row['group_id']].append(row)
    # A club's file carries the whole table of every group it played in, so its
    # position can be shown with the same rule as on the league page.
    for rows in by_group.values():
        for club in sorted({r['club_id'] for r in rows if r['club_id']}):
            groups['club'][club].setdefault('standings',[]).extend(rows)
    for club, rows in (squads or {}).items():
        groups['club'][club]['club_players'] = {club: rows}
    folder=dist/'records';folder.mkdir(exist_ok=True)
    paths={kind:{} for kind in groups}
    for kind, entries in groups.items():
        for ident, records in sorted(entries.items()):
            if 'rankings' in records:records={**records,'rankings':pack_rankings(records['rankings'])}
            body=json.dumps(records,ensure_ascii=False,separators=(',',':'))+'\n'
            name=kind+'-'+hashlib.sha256(body.encode()).hexdigest()[:24]+'.json'
            (folder/name).write_text(body,encoding='utf-8')
            paths[kind][ident]='records/'+name
    return paths


VERSION_FORMAT = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)')


def read_version(root=ROOT):
    """The site's release version, from the committed VERSION file.

    The file is the only source: reading Git or the clock here would make the same
    commit build differently in CI. scripts/release.py is what changes it. A copy
    of the project without the file builds an unversioned site.
    """
    path = root/'VERSION'
    if not path.exists():
        return None
    version = path.read_text(encoding='utf-8').strip()
    if not VERSION_FORMAT.fullmatch(version):
        raise SystemExit(f'VERSION must hold MAJOR.MINOR.PATCH, found {version!r}')
    return version


def list_summaries(data):
    """Counts for list pages, which load no result files. Completed singles only."""
    from collections import Counter, defaultdict
    entrants, played, won = defaultdict(set), Counter(), Counter()
    for m in data.get('matches', []):
        if m['status'] != 'completed':
            continue
        for ident in (m['player1_id'], m['player2_id']):
            entrants[m['event_id']].add(ident)
            played[ident] += 1
        if m.get('winner_id'):
            won[m['winner_id']] += 1
    return ({ident: len(players) for ident, players in sorted(entrants.items())},
            {ident: [played[ident], won[ident]] for ident in sorted(played)})


def data_through(data):
    """The dates that tell a visitor how fresh the archive is: the newest result, the day
    the source was last checked for results, and the official ranking in force."""
    results = max((r['date'] for kind in ('matches', 'doubles', 'fixtures') for r in data.get(kind, []) if r.get('date')), default='')
    checked = data.get('meta', {}).get('provenance', {}).get('coverage', {}).get('batch', {}).get('as_of', '')
    rankings = max((r['date'] for r in data.get('rankings', []) if r.get('date')), default='')
    return {key: value for key, value in (('results', results), ('checked', checked), ('rankings', rankings)) if value}


def slim(hosted):
    """Leave out of the hosted page the audit fields it never shows.

    coverage.json, provenance.json and the offline copy keep every one of them. New
    containers are built, so the rows shared with the offline copy stay untouched.
    """
    for kind in ('players', 'events'):
        if kind in hosted:
            hosted[kind] = [{k: v for k, v in row.items() if k not in ('source_id', 'identity_basis')} for row in hosted[kind]]
    provenance = hosted['meta'].get('provenance') or {}
    if isinstance(provenance.get('coverage'), dict):
        coverage = {k: v for k, v in provenance['coverage'].items() if k != 'issues'}
        if isinstance(coverage.get('events'), dict):
            coverage['events'] = {i: {k: v for k, v in e.items() if k != 'adapter_sha256'} for i, e in coverage['events'].items()}
        if isinstance(coverage.get('batch'), dict):
            coverage['batch'] = {k: v for k, v in coverage['batch'].items() if k != 'processed_order'}
        if isinstance(coverage.get('rankings'), list):
            coverage['rankings'] = [{k: v for k, v in r.items() if k != 'source_id'} for r in coverage['rankings']]
        hosted['meta']['provenance'] = {**provenance, 'coverage': coverage}
    return hosted


def build_site(root=ROOT):
    data = json.loads((root/'data'/'catalog.json').read_text(encoding='utf-8'))
    data.setdefault('meta', {})
    # Placeholders keep the key order; the counts are filled in once identities are corrected.
    data['meta']['event_player_counts'] = data['meta']['player_summary'] = None
    provenance=data.get('meta',{}).get('provenance',{})
    mark_reviewed_singles(data, root)
    walkovers = reviewed_walkovers.load(root/'data'/'reviewed-walkovers.json',
        provenance.get('requests', {}), {e['id'] for e in data.get('events', [])})
    # Keep the detailed audit downloadable without parsing every request in the UI.
    if provenance:
        data['meta']['provenance']={k:v for k,v in provenance.items() if k!='requests'}
    # Official ranking history lives outside the collector's imports (see ranking_history.py).
    history=ranking_history.load(root/'imports'/'ranking-history',data)
    ranking_history.merge(data,history)
    # League standings as the source publishes them, also outside the collector (see standings.py).
    table=standings.load(root/'imports'/'standings',data)
    standings.merge(data,table)
    # Reviewed corrections of source identities, applied last so they reach every table
    # (see identity_corrections.py). Everything below counts corrected identities.
    corrections=identity_corrections.load(root/'data'/'identity-corrections.json',data)
    identity_corrections.apply(data,corrections)
    # The release guard compares preserved inventory. Site statistics use the eligible subset.
    inventory={kind:len(data.get(kind,[])) for kind in ('events','players','clubs','matches','doubles','fixtures','rankings')}
    history_register.apply(data, root/'data'/'a2-history.json')
    reviewed_walkovers.apply(data, walkovers)
    # Movement since each category's previous list, on the corrected identities.
    ranking_moves(data.get('rankings',[]))
    data['meta']['event_player_counts'], data['meta']['player_summary'] = list_summaries(data)
    through = data_through(data)
    if through:
        data['meta']['data_through'] = through
    css = (root/'src'/'style.css').read_text(encoding='utf-8')
    js = (root/'src'/'app.js').read_text(encoding='utf-8')
    template = (root/'src'/'template.html').read_text(encoding='utf-8')
    import re
    def render(payload):
        # Source text cannot close the JSON element; template markers in data stay literal.
        serialized=json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
        replacements={'/*INLINE_CSS*/':css,'/*INLINE_JS*/':js,'/*INLINE_JSON*/':serialized}
        return re.sub(r'/\*INLINE_(?:CSS|JS|JSON)\*/',lambda m:replacements[m[0]],template)
    # Set here and not by the importer, so a release leaves data/catalog.json untouched.
    version=read_version(root)
    if version:data['meta']['version']=version
    context,squads=match_ranks(data),club_players(data)
    # Highlights of the latest week of play; both pages carry them, as the hosted one holds no matches.
    digest=weekly_digest(data,context)
    if digest:data['meta']['digest']=digest
    latest=latest_days(data)
    if latest['players'] or latest['clubs']:data['meta']['latest']=latest
    # The records page's lists: inline in the portable page; the hosted page, which holds no matches,
    # loads them on that route as one file, the same for every visitor (see write_records).
    records=record_tables(data)
    # Reigns at number one, from the ranking lists: an optional key, for the whole archive only.
    records=with_record(records,'reigns',ranking_reigns(data))
    records=add_unbeaten_teams(records,data)
    # The archive in numbers, with no names: beside the lists, in the same file.
    # Who won each individual knockout draw, where the results leave no other reading: inline in
    # both pages, since the competition, athlete and club pages all read it. The records page
    # lists who won the most, for the whole archive only.
    winners=draw_winners(data)
    if winners:data['meta']['winners']=winners
    records=with_record(records,'titles',title_places(winners))
    numbers=archive_numbers(data)
    if records and numbers:records['numbers']=numbers
    if records:data['records']=records
    html=render({**data,'rankings':pack_rankings(data.get('rankings',[])),
                 **({'match_ranks':pack_match_ranks(context)} if context else {}),
                 **({'club_players':squads} if squads else {})})
    dist = root/'dist'
    dist.mkdir(exist_ok=True)
    latest={}
    for row in data.get('rankings',[]):
        latest[row['category']]=max(latest.get(row['category'],''),row['date'])
    hosted={**data,'matches':[],'doubles':[],'fixtures':[],'meta':dict(data.get('meta',{})),
            # Inline copy of the latest snapshot only; each player's file and each
            # snapshot date file carry the rest.
            'rankings':pack_rankings([r for r in data.get('rankings',[]) if r['date']==latest[r['category']]])}
    if table:hosted['standings']=[]  # each league's file carries its own rows
    slim(hosted)
    hosted['meta']['partitions']=partition_results(data,dist,context,squads)
    hosted.pop('records',None)
    if records:hosted['meta']['partitions']['records']=write_records(records,dist)
    dates_by_category={}
    for row in data.get('rankings',[]):
        dates_by_category.setdefault(row['category'],set()).add(row['date'])
    hosted['meta']['ranking_dates']={c:sorted(d,reverse=True) for c,d in sorted(dates_by_category.items())}
    hosted['meta']['table_counts']={kind:len(data.get(kind,[])) for kind in ('matches','doubles','fixtures','rankings')}
    from collections import Counter
    hosted['meta']['event_match_counts']=dict(Counter(m['event_id'] for m in data.get('matches',[]) if m['status']=='completed'))
    hosted['meta']['release_id']=hashlib.sha256(html.encode()).hexdigest()
    hosted_html=render(hosted)
    marker=dist/'version.json.tmp'
    # The totals let an update compare the public site before and after a release (scripts/update_site.py).
    marker.write_text(json.dumps({'release_id':hosted['meta']['release_id'],
        'dataset_sha256':hosted['meta'].get('dataset_sha256'),
        'counts':inventory,
        **({'eligible_counts':hosted['meta']['table_counts'], **reviewed_walkovers.counts(data)} if 'historical' in data else {}),
        **({'version':version} if version else {})},sort_keys=True)+'\n')
    marker.replace(dist/'version.json')
    if provenance:
        for name,value in (('provenance.json',provenance),('coverage.json',provenance.get('coverage',{}))):
            serialized_report=json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
            for folder in (root,dist):
                report=folder/name
                temporary=report.with_suffix('.json.tmp')
                temporary.write_text(serialized_report,encoding='utf-8')
                temporary.replace(report)
    # Published in dist/ only: an untracked file in the checkout would stop the collector.
    for name,extra in (('ranking-history-provenance.json',history and history['manifest']),
                       ('standings-provenance.json',table and table['manifest']),
                       ('identity-corrections.json',corrections and corrections['table'])):
        if extra:
            report=dist/name
            temporary=report.with_suffix('.json.tmp')
            temporary.write_text(json.dumps(extra,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
            temporary.replace(report)
    # The picture a shared link shows (og:image in src/template.html), drawn from src/share-image.html.
    share=root/'src'/'share-image.png'
    if share.is_file():
        temporary=dist/'share-image.png.tmp'
        temporary.write_bytes(share.read_bytes())
        temporary.replace(dist/'share-image.png')
    for path,content in ((root/'index.html',html),(dist/'offline.html',html),(dist/'index.html',hosted_html)):
        temporary = path.with_suffix('.html.tmp')
        temporary.write_text(content,encoding='utf-8')
        temporary.replace(path)
    current={path for entries in hosted['meta']['partitions'].values() for path in entries.values()}
    for path in (dist/'records').glob('*.json'):
        if path.relative_to(dist).as_posix() not in current:path.unlink()
    return html


if __name__ == '__main__':
    output = build_site()
    print('Built portable index.html:',round(len(output.encode('utf-8'))/1024),'KiB;',
          'hosted dist/index.html:',round((ROOT/'dist'/'index.html').stat().st_size/1024),'KiB + static result files')
