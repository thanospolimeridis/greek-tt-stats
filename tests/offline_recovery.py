"""Synthetic archives, pages and reviews for the one-off recoveries (scripts/recover_*.py).

Each recovery is pinned to a review in data/ and to private source pages by SHA-256. The tests never read
those pages. They write a review and pages of their own, with invented athletes, and point the script's pins
at them (pinned()). The archive before the recovery is made by the collector itself, so the rows a recovery
brings back are really rows the collector refuses, for the reason the review names.
"""
import contextlib
import csv
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from historical import game_score
from import_csv import DataError
from ttscore import BASE, Importer, digest, schedule_rows
import test_refresh

WHEN = '2026-12-14T10:00:00+00:00'


def schedule(discipline, *games):
    """A results page. Each game: (id, round, 'yy-mm-dd / hh:mm', table, participants, game scores, final score)."""
    rows = ''.join(f'<tr id="game-{game}">'+''.join(f'<td>{cell}</td>' for cell in cells)+'</tr>' for game, *cells in games)
    return f'<script>refreshScheduleTable({discipline})</script><table id="scheduleTable">{rows}</table>'


def person(number, last, first='A', **more):
    return {'AM': str(number) if number else '', 'LastName': last, 'FirstName': first, **more}


def rubber(row, home, away, points, score, *, winner=None, partners=None, position=('A1', 'B1')):
    """One line of a team sheet. home, away and partners are (local number, person); points is '11:5|...'."""
    game = {'ID': row, 'Home': home[0], 'Away': away[0], 'Home_2': '-1', 'Away_2': '-1', 'Countable': '1', 'Winsets': '3', 'Score': score,
            'Home_player': position[0], 'Away_player': position[1]}
    a, b = map(int, score.split('-'))
    game['Winner'] = winner if winner is not None else (home if a > b else away)[0]
    games = [game_.split(':') for game_ in points.split('|')]
    for n in range(1, 8):
        game[f'{n}H'], game[f'{n}A'] = games[n-1] if n <= len(games) else ('0', '0')
    line = {'team_games': game, 'homep_1': home[1], 'awayp_1': away[1]}
    if partners:
        game['Home_2'], game['Away_2'] = partners[0][0], partners[1][0]
        line.update(homep_2=partners[0][1], awayp_2=partners[1][1])
    return line


def unused(row):
    line = rubber(row, ('0', {}), ('0', {}), '0:0', '0-0', winner='-1')
    line['team_games']['Score'] = ''
    return line


class Archive:
    """An archive as published before a recovery, and the capture folder its pages are in."""

    def __init__(self, root):
        self.root = Path(root)
        self.base, self.capture, self.out = self.root/'base', self.root/'capture', self.root/'out'
        self.cache = self.capture/'ttscore'
        self.cache.mkdir(parents=True)
        self.importer = Importer(SimpleNamespace(records={}))
        self.data, self.coverage = self.importer.data, self.importer.coverage
        self.coverage.update(events={}, team_tournaments={})
        self.requests = self.importer.client.records
        self.listing = self.page('/customer/24', 'events')

    def page(self, path, body, form=None, cited=True):
        """A source page in the capture folder. cited: the published archive already names it as evidence."""
        body = body if isinstance(body, str) else json.dumps(body)
        key = test_refresh.store(self.cache, path, body, form, WHEN)
        if cited:
            self.requests[key] = self.meta(key)
        return key

    def meta(self, key):
        return json.loads((self.cache/f'{key}.json').read_text())

    def sha(self, key):
        return self.meta(key)['sha256']

    def event(self, number, **coverage):
        self.importer.put('events', {'id': 'ttscore-'+number, 'name': 'Event '+number, 'season': '2025-26', 'start_date': '2025-09-01',
                                     'end_date': '2026-06-30', 'source_url': f'{BASE}/customer/24/event/{number}', 'source_id': self.listing})
        self.coverage['events'][number] = {'singles': 0, 'doubles': 0, **coverage}

    def player(self, who):
        return self.importer.player(who['AM'], who['LastName']+' '+who['FirstName'], 'x', self.listing)

    def single(self, event, ident, home, away, day):
        """Any other published result of the event."""
        self.importer.put('matches', {'id': ident, 'event_id': 'ttscore-'+event, 'date': day, 'player1_id': self.player(home),
                                      'player2_id': self.player(away), 'winner_id': self.player(home), 'status': 'completed', 'score1': '3', 'score2': '0',
                                      'games': '11:1|11:1|11:1', 'best_of': '5', 'round': '1', 'category': 'Men', 'phase': 'groups',
                                      'club1_id': self.importer.club('Club A'), 'club2_id': self.importer.club('Club B'),
                                      'source_url': BASE+'/x', 'source_id': self.listing})
        self.coverage['events'][event]['singles'] += 1

    def fixture(self, event, game, day, lines, *, clubs=('Club A', 'Club B'), category='Men', phase='groups', round_='1', scope='team_tournaments',
                total=None, options=None, publish=True, shown=None):
        """A team match and its sheet, imported as the collector does. Returns (schedule key, sheet key).
        shown: cells of the schedule page that differ from the match, by position."""
        total = total or [sum(t['team_games']['Winner'] == t['team_games'][side] for t in lines) for side in ('Home', 'Away')]
        page = '/tournament_groups_league.php' if scope == 'leagues' else '/rounds_schedule2.php'
        cells = {**dict(enumerate((round_, day[2:]+' / 10:00', '1', ' - '.join(clubs), '', f'{total[0]} - {total[1]}'))), **(shown or {})}
        source = self.page(f'{page}?group=7{game}&customer=24', schedule(2, (game, *cells.values())))
        sheet = self.page(f'/admin/ajax/team_games.php?game={game}&customer=24', {'data': lines, 'options': options or {}})
        home, away = [self.importer.club(name) for name in clubs]
        fixture = {'id': 'ttscore-game-'+game, 'event_id': 'ttscore-'+event, 'date': day, 'home_club_id': home, 'away_club_id': away, 'status': 'completed',
                   'home_score': str(total[0]), 'away_score': str(total[1]), 'source_url': BASE+page, 'source_id': source}
        if not publish:
            return source, sheet
        self.importer.put('fixtures', fixture)
        counts = self.coverage[scope].setdefault(event, {'singles_imported': 0, 'doubles_imported': 0, 'excluded_rows': 0, 'review_rows': 0})
        for line in lines:
            try:
                row = self.importer.team_match(line, event, fixture, sheet, category, round_)
            except DataError as exc:
                counts['excluded_rows'] += 1
                counts['review_rows'] += 1
                self.issue(event, game, str(exc), sheet, row=line['team_games']['ID'])
                continue
            if row:
                kind = 'doubles' if 'winner_side' in row else 'singles'
                self.importer.put('doubles' if kind == 'doubles' else 'matches', {**row, 'phase': phase})
                counts[kind+'_imported'] += 1
                self.coverage['events'][event][kind] += 1
        return source, sheet

    def results(self, event, group, *games, discipline=0):
        """A results page of individual games, none of which the collector could take."""
        key = self.page(f'/rounds_schedule2.php?group={group}&customer=24', schedule(discipline, *games))
        for game, cells in schedule_rows(schedule(discipline, *games)):
            try:
                game_score(cells)
            except DataError as exc:
                self.issue(event, game, str(exc), key)
        return key

    def issue(self, event, game, reason, source, **more):
        self.coverage['issues'].append({'event': event, 'game': game, 'reason': reason, 'source_id': source, **more})

    def export(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.importer.export(self.base)

    def rename(self, ident):
        """File a reviewed result under a name that is not the row's own (its number stays)."""
        entries = self.review['entries']
        entries['other-'+ident.split('-')[-1]] = entries.pop(ident)

    def rows(self, kind, folder=None):
        with ((folder or self.out)/f'{kind}.csv').open(encoding='utf-8', newline='') as source:
            return {row['id']: {k: v for k, v in row.items() if v} for row in csv.DictReader(source)}

    def after(self):
        return json.loads((self.out/'provenance.json').read_text())['coverage']

    def pin(self, module, review, name='REVIEW', sha='SHA'):
        """Point a recovery's pinned review at this one, for the length of a with block."""
        path = self.root/'review.json'
        path.write_text(json.dumps(review, ensure_ascii=False), encoding='utf-8')
        return patch.multiple(module, **{name: path, sha: digest(path.read_bytes())})

    def recover(self, module):
        with contextlib.redirect_stdout(io.StringIO()):
            module.recover(self.base, self.capture, self.out)
