"""The recovery of results without a day, on an invented competition the collector itself reads."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the shared fixtures
import recover_undated_singles as undated  # noqa: E402
from historical import History  # noqa: E402
from import_csv import DataError  # noqa: E402
from ttscore import Client, digest  # noqa: E402
import test_historical  # noqa: E402

GROUP = '/rounds_schedule2.php?group=100&customer=24'
NOTICE = '/admin/ajax/event_notices.php?event=1&customer=24'
SATURDAY, SUNDAY = '2025-11-08', '2025-11-09'
PLAYED = (('10', 'Testopoulos A. - Test B.', '11-6 11-4 11-9', '3-0'), ('11', 'Testopoulos A. - Test E.', '11-5 5-11 11-5 11-5', '3-1'))


class RecoverUndatedSingles(unittest.TestCase):
    def setUp(self):
        test_historical.no_network(self)

    def prepare(self, *, listed=(SATURDAY, SATURDAY), shown=' / ', bracket=SATURDAY, basis='listing', days=None, notice=None, spec=None, kept=True):
        """An archive as published before the recovery, its pages and a review. shown: the day cell of the group's rows."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.base, self.capture, self.out = self.root/'base', self.root/'capture', self.root/'out'
        cache = self.capture/'ttscore'

        class Site(test_historical.Source):
            BRACKET = {key: (game[0], bracket[2:], *game[2:]) for key, game in test_historical.Source.BRACKET.items()}

            def put(self, path, body, form=None):
                if path == '/customer_events.php':
                    first, last = ('/'.join(reversed(day[2:].split('-'))) for day in listed)
                    body = body.replace('08/11/25-09/11/25', f'{first}-{last}')
                super().put(path, body, form)
        site = Site(cache)
        site.tournament()
        rows = ''.join(f'<tr id="game-{game}"><td>1</td><td>{shown}</td><td></td><td>{names}</td><td class="sets-col">{points} </td><td>{score}</td></tr>'
                       for game, names, points, score in PLAYED)
        rows += '<tr id="game-12"><td>1</td><td> / </td><td></td><td>Test B. - Test E.</td><td>W.O</td><td>3-0</td></tr>'
        site.put(GROUP, f'<script>refreshScheduleTable(0)</script><table id="scheduleTable">{rows}</table>')
        with contextlib.redirect_stdout(io.StringIO()):
            collector = History(Client(cache, offline=True))
            collector.catalog()
            collector.event('1', as_of='2026-03-15')
            collector.coverage['events']['1']['adapter_sha256'] = 'as it was'
            collector.coverage['batch'] = {'as_of': '2026-03-15', 'processed_order': ['7']}
            collector.export(self.base)
        review = {'basis': basis, 'days': days or [{'date': SATURDAY, 'category': 'Men', 'games': ['10', '11']}]}
        if notice is not None:
            body = json.dumps({'data': [{'noticesboard': {'EventID': '1', 'Date': '2025-11-01', 'Body': f'<p>{notice}</p>\n'}}]})
            if kept:
                site.put(NOTICE, body)
            review['notice'] = {'source_id': test_historical.request_key(NOTICE)[0], 'sha256': digest(body.encode()), 'date': '2025-11-01', 'text': notice}
        review.update(spec or {})
        self.review = {'reviewed': '2026-12-29', 'events': {'1': review}}

    def recover(self):
        path = self.root/'review.json'
        path.write_text(json.dumps(self.review, ensure_ascii=False), encoding='utf-8')
        with patch.multiple(undated, REVIEW=path, SHA=digest(path.read_bytes()), NAMED={'Men': 'Άνδρες'}), contextlib.redirect_stdout(io.StringIO()):
            undated.recover(self.base, self.capture, self.out)

    def refused(self, message):
        with self.assertRaisesRegex(DataError, message):
            self.recover()
        self.assertFalse(self.out.exists(), 'nothing is written')

    def test_the_reviewed_results_join_and_nothing_else_changes(self):
        self.prepare()
        before = json.loads((self.base/'provenance.json').read_text())['coverage']
        self.assertEqual([i['game'] for i in before['issues']], ['10', '11', '12'])
        self.recover()
        old, new = (test_historical.rows(folder, 'matches') for folder in (self.base, self.out))
        self.assertEqual({ident: new[ident] for ident in old}, old)
        self.assertEqual(set(new)-set(old), {'ttscore-game-10', 'ttscore-game-11'})
        row = new['ttscore-game-11']
        self.assertEqual([row[k] for k in ('date', 'player1_id', 'player2_id', 'winner_id', 'games', 'category', 'phase', 'source_id')],
                         [SATURDAY, 'httf-111', 'httf-115', 'httf-111', '11:5|5:11|11:5|11:5', 'Men', 'groups', test_historical.request_key(GROUP)[0]])
        for name in ('events', 'players', 'clubs', 'doubles', 'fixtures'):
            self.assertEqual((self.out/f'{name}.csv').read_bytes(), (self.base/f'{name}.csv').read_bytes(), name)
        after = json.loads((self.out/'provenance.json').read_text())['coverage']
        self.assertEqual(after['issues'], before['issues'][2:], 'the walkover stays an open question')
        self.assertEqual(after['events']['1'], {**before['events']['1'], 'singles': before['events']['1']['singles']+2, 'issues': 1})
        self.assertEqual((after['batch'], after['reviewed_dates']), (before['batch'], self.review))
        self.base, self.out = self.out, self.root/'again'
        self.refused('Already recovered')

    def test_each_basis_is_accepted_when_the_source_says_so(self):
        weekend = {'listed': (SATURDAY, SUNDAY), 'basis': 'notice_by_category'}
        for name, change in (
                ('the row prints the day', {'basis': 'printed', 'shown': '25-11-08 / '}), ('the row prints an hour', {'shown': ' / 10:00'}),
                ('the announcement agrees', {'basis': 'listing_and_notice', 'notice': 'Σάββατο 8/11 ώρα 10.00 π.μ.'}),
                ('it names the weekday only', {'basis': 'listing_and_notice', 'notice': 'Σάββατο 10.00 π.μ.'}),
                ('the dated results agree', {'basis': 'listing_and_dated_results'}),
                ('a day for the category', {**weekend, 'notice': 'Άνδρες : Σάββατο 8/11 ώρα 11.00 Γυναίκες : Κυριακή 9/11'})):
            with self.subTest(name):
                self.prepare(**change)
                self.recover()
                self.assertEqual(test_historical.rows(self.out, 'matches')['ttscore-game-10']['date'], SATURDAY)

    def test_a_day_the_source_does_not_give_is_refused(self):
        for name, change, message in (
                ('listed for two days', {'listed': (SATURDAY, SUNDAY)}, 'not a one-day competition'),
                ('outside the competition', {'listed': (SUNDAY, SUNDAY)}, 'outside the competition'),
                ('the row prints another day', {'basis': 'printed', 'shown': '25-11-07 / '}, 'shows another day'),
                ('the announcement names another day', {'basis': 'listing_and_notice', 'notice': 'Κυριακή 9/11 ώρα 10.00'}, 'names another day'),
                ('a weekday that was not that date', {'basis': 'listing_and_notice', 'notice': 'Κυριακή 8/11'}, 'names another day'),
                ('other results are of another day', {'basis': 'listing_and_dated_results', 'bracket': SUNDAY}, 'of other days'),
                ('the category has another day', {'listed': (SATURDAY, SUNDAY), 'basis': 'notice_by_category',
                                                  'notice': 'Γυναίκες : Σάββατο 8/11 Άνδρες : Κυριακή 9/11'}, 'no day announced for Men'),
                ('no announcement for that basis', {'basis': 'listing_and_notice'}, 'unknown basis'),
                ('an announcement never saved', {'basis': 'listing_and_notice', 'notice': 'Σάββατο 8/11', 'kept': False}, 'not in the capture folder'),
                ('a basis nobody defined', {'basis': 'guess'}, 'unknown basis')):
            with self.subTest(name):
                self.prepare(**change)
                self.refused(message)

    def test_an_announcement_other_than_the_reviewed_one_is_refused(self):
        for change, message in (({'sha256': '0'*64}, 'another announcement'), ({'text': 'Σάββατο 8/11 ώρα 9'}, 'says something else')):
            self.prepare(basis='listing_and_notice', notice='Σάββατο 8/11')
            self.review['events']['1']['notice'].update(change)
            self.refused(message)

    def test_the_review_must_name_exactly_the_results_without_a_day(self):
        def day(*games, category='Men'):
            return [{'date': SATURDAY, 'category': category, 'games': list(games)}]
        for name, days, message in (('one left out', day('10'), ''), ('a walkover', day('10', '11', '12'), 'another reason'),
                                    ('one that has a day', day('10', '11', '20'), 'another reason'), ('one twice', day('10', '11', '10'), 'reviewed twice'),
                                    ('another category', day('10', '11', category='Women'), 'not read as reviewed')):
            with self.subTest(name):
                self.prepare(days=days)
                if name == 'one left out':
                    self.recover()  # it stays an open question, as before
                    self.assertNotIn('ttscore-game-11', test_historical.rows(self.out, 'matches'))
                else:
                    self.refused(message)

    def test_a_result_held_under_another_number_is_not_added_twice(self):
        same = (('10', 'Testopoulos A. - Test B.', '11-5 11-5 11-5', '3-0'), PLAYED[1])  # as in the bracket, on the same day
        with patch.object(sys.modules[__name__], 'PLAYED', same):
            self.prepare()
        self.refused('held already under another number')

    def test_changed_evidence_a_changed_review_or_a_used_folder_stops_it(self):
        self.prepare()
        body = self.capture/'ttscore'/(test_historical.request_key(GROUP)[0]+'.body')
        page = body.read_bytes()
        body.write_bytes(page.replace(b'11-6 11-4 11-9', b'11-9 11-4 11-9'))
        with self.assertRaisesRegex(ValueError, 'missing_or_corrupt_capture'):
            self.recover()
        body.write_bytes(page)
        with patch.object(undated, 'SHA', '0'*64), self.assertRaisesRegex(DataError, 'Review changed'):
            undated.recover(self.base, self.capture, self.out)
        self.out.mkdir()
        with self.assertRaisesRegex(DataError, 'new staging folder'):
            self.recover()

    def test_the_published_review_is_the_one_the_script_is_pinned_to(self):
        blob = undated.REVIEW.read_bytes()
        self.assertEqual(digest(blob), undated.SHA)
        games = [game for spec in json.loads(blob)['events'].values() for part in spec['days'] for game in part['games']]
        self.assertEqual((len(games), len(set(games))), (502, 502))


if __name__ == '__main__':
    unittest.main()
