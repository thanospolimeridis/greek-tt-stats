"""The seasons of the federation's earlier accounts join the archive once, and no refresh mistakes them for lost ones."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_earlier_seasons as earlier  # noqa: E402
import refresh  # noqa: E402
from import_csv import DataError  # noqa: E402
from ttscore import Client  # noqa: E402
from test_refresh import CycleFixture, Source, grid, rows  # noqa: E402

LISTS = {'1': [('51', 'Spring Open', '25/02/17-26/02/17')],
         '5': [('52', 'Autumn Open', '30/09/17-01/10/17')],
         '11': [('53', 'Qualifier', '10/02/18-10/02/18')]}


class EarlierSeasonsTests(CycleFixture):
    def work(self, lists=LISTS):
        """An archive a refresh has published, and the source pages of the earlier accounts."""
        self.first_cycle()
        work = earlier.Import(folder=self.root/'cycles'/'earlier-seasons', destination=self.published, readme=self.root/'README.md',
                              plan_path=self.root/'plan.json', clock=lambda: '2026-11-22T06:00:00+00:00',
                              caches=[self.root/'cycles'/'2026-11-20'/'cache'])
        source = Source(work.cache, '2026-11-22T07:00:00+00:00')
        for account, events in lists.items():
            source.put('/customer_events.php', grid(*events).replace('/customer/24/', f'/customer/{account}/'),
                       {'customer': account, 'season': '', 'getStats': '1'})
        for number, (event, day) in enumerate((('51', '17-02-25'), ('52', '17-09-30'), ('53', '18-02-10')), 1):
            source.league(event, f'9{number}', [(f'90{number}', day, '1-0')], self.TABLE, {f'90{number}': (f'900{number}', True)})
        return work

    def test_the_seasons_are_added_and_everything_published_stays(self):
        work = self.work()
        before = {kind: rows(self.published, kind) for kind in ('matches', 'fixtures', 'players', 'clubs', 'events')}
        published = {path.name: path.read_bytes() for path in self.published.iterdir()}
        self.assertEqual(earlier.collect(work, offline=True), {'checked': 3, 'pending': 0})
        self.assertEqual({path.name: path.read_bytes() for path in self.published.iterdir()}, published, 'collecting publishes nothing')
        self.assertEqual(earlier.collect(work, offline=True), {'checked': 3, 'pending': 0}, 'a second run goes on where the first one ended')
        self.assertEqual(earlier.promote(work)['counts']['matches'], len(before['matches'])+3)
        after = {kind: rows(self.published, kind) for kind in before}
        for kind, held in before.items():
            self.assertEqual({ident: after[kind][ident] for ident in held}, held, kind)
        self.assertEqual({ident: (row['season'], row['source_status'], row['source_url'].rsplit('/', 4)[1:]) for ident, row in after['events'].items()
                          if ident not in before['events']},
                         {f'ttscore-{event}': (season, refresh.EARLIER_ACCOUNT, ['customer', '24', 'event', event])
                          for event, season in (('51', '2016-17'), ('52', '2017-18'), ('53', '2017-18'))})
        self.assertEqual(after['matches']['ttscore-team-game-9001']['date'], '2017-02-25')
        plan = json.loads((self.root/'plan.json').read_text())
        coverage = json.loads((self.published/'provenance.json').read_text())['coverage']
        self.assertEqual((plan['kind'], plan['as_of'], coverage['batch']['as_of']), ('earlier_seasons', '2026-11-20', '2026-11-20'))
        self.assertEqual((coverage['event_catalog']['count'], coverage['earlier_accounts']['count']), (2, 3))
        self.assertIn('- **3 more events** from the public listings', (self.root/'README.md').read_text())

    def test_the_next_refresh_neither_misses_them_nor_asks_for_them(self):
        work = self.work()
        earlier.collect(work, offline=True)
        earlier.promote(work)
        held = {kind: rows(self.published, kind) for kind in ('matches', 'events')}
        cycle = self.second_cycle()
        plan, _, summary = self.run_cycle(cycle)
        self.assertNotIn('delisted', plan['catalog_changes'])
        self.assertEqual(([item['event'] for item in plan['queue']], plan['deferred']), (['1'], []))
        self.assertEqual((refresh.unusual(cycle, plan), refresh.issues(cycle, plan)), ([], []))
        self.assertEqual(summary['counts']['matches'], len(held['matches'])+1)
        after = {kind: rows(self.published, kind) for kind in held}
        self.assertEqual({i: after['events'][i] for i in ('ttscore-51', 'ttscore-52', 'ttscore-53')},
                         {i: held['events'][i] for i in ('ttscore-51', 'ttscore-52', 'ttscore-53')})
        self.assertIn('- **3 more events**', (self.root/'README.md').read_text(), 'the count of the earlier accounts outlives a refresh')
        self.assertNotIn('earlier-seasons', [folder.name for folder in __import__('update_site').unfinished(self.root/'cycles')],
                         'the weekly job must never drop the evidence')

    def test_a_listing_that_is_not_what_was_reviewed_stops_the_import(self):
        work = self.work()
        client = lambda: Client(work.cache, offline=True)  # noqa: E731
        put = lambda account, events: Source(work.cache, '2026-11-22T07:00:00+00:00').put(  # noqa: E731
            '/customer_events.php', grid(*events).replace('/customer/24/', f'/customer/{account}/'), {'customer': account, 'season': '', 'getStats': '1'})
        put('1', [('51', 'Spring Open', '25/02/18-26/02/18')])
        with self.assertRaisesRegex(DataError, 'ttscore-51: its dates are outside the season 2016-17'):
            earlier.listed(client())
        put('1', [])
        with self.assertRaisesRegex(DataError, 'Account 1 lists no competition'):
            earlier.listed(client())
        put('1', LISTS['1'])
        put('11', LISTS['5'])
        with self.assertRaisesRegex(DataError, 'ttscore-52: listed by two accounts'):
            earlier.listed(client())
        put('11', [('2', 'Past League', '10/02/18-10/02/18')])
        with self.assertRaisesRegex(DataError, 'Already in the archive: ttscore-2'):
            earlier.write_base(self.published, self.root/'base', client())

    def test_other_unchecked_competitions_are_never_swept_in(self):
        work = self.work()
        earlier.collect(work, offline=True)
        text = (work.base/'provenance.json').read_text()
        manifest = json.loads(text)
        del manifest['coverage']['events']['2'], manifest['coverage']['leagues']['2']
        (work.base/'provenance.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(DataError, r'other unchecked competitions \(2\)'):
            earlier.make(work.base, self.published, 'now', {})

    def test_an_archive_that_moved_on_or_a_changed_listing_is_not_overwritten(self):
        work = self.work()
        earlier.collect(work, offline=True)
        base = (work.base/'events.csv').read_bytes()
        (work.base/'events.csv').write_bytes(base.replace(b'Spring Open', b'Spring Cup'))
        with self.assertRaisesRegex(DataError, 'do not replay'):
            earlier.promote(work)
        (work.base/'events.csv').write_bytes(base)
        self.run_cycle(self.second_cycle())
        published = (self.published/'provenance.json').read_bytes()
        with self.assertRaisesRegex(DataError, 'has changed since the collection began'):
            earlier.promote(work)
        self.assertEqual((self.published/'provenance.json').read_bytes(), published)


class CommandTests(unittest.TestCase):
    def test_each_step_prints_its_result(self):
        for step in ('collect', 'promote'):
            with patch.object(sys, 'argv', ['x', step]), patch.object(earlier, step, return_value={'step': step}), \
                    contextlib.redirect_stdout(io.StringIO()) as printed:
                earlier.main()
            self.assertEqual(json.loads(printed.getvalue()), {'step': step})

    def test_the_evidence_is_kept_where_later_audits_and_the_backup_look(self):
        work = earlier.Import()
        self.assertEqual(work.cache, refresh.CYCLES/'earlier-seasons'/'cache')
        self.assertNotIn(work.cache, work.other_caches())
        self.assertEqual(work.other_caches()[-1], refresh.FIRST_CACHE)


if __name__ == '__main__':
    unittest.main()
