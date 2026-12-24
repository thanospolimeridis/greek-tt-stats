"""Refresh cycles: competitions checked again must keep what is published (synthetic source only)."""
import argparse
import contextlib
import copy
import csv
import datetime as dt
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import refresh  # noqa: E402
from batch_import import batch_coverage, checked_in_plan, merge_event  # noqa: E402
from historical import History  # noqa: E402
from import_csv import TYPES, DataError  # noqa: E402
from release_batch import corrections_line, coverage_section  # noqa: E402
from ttscore import BASE, Client, Importer, digest  # noqa: E402
from validate_batch import audit, audit_cache  # noqa: E402
import test_check_no_loss  # noqa: E402
import test_standings  # noqa: E402

OPEN = {'scope': 'available_results', 'date_status': 'ongoing'}


class RecheckRuleTests(unittest.TestCase):
    def test_a_record_counts_only_when_it_is_the_check_the_plan_asks_for(self):
        partial = {'scope': 'available_results', 'snapshot_date': '2026-11-20'}
        self.assertFalse(checked_in_plan(None, {'event': '1'}, '2026-11-27'))
        self.assertTrue(checked_in_plan({}, {'event': '1'}, '2026-11-27'))  # an archive plan: checked once is checked
        self.assertTrue(checked_in_plan(partial, {'event': '1', **OPEN}, '2026-11-20'))
        self.assertFalse(checked_in_plan(partial, {'event': '1', **OPEN}, '2026-11-27'))  # an open one needs the new cutoff
        self.assertFalse(checked_in_plan(partial, {'event': '1'}, '2026-11-27'))  # finished since: needs a complete check
        self.assertFalse(checked_in_plan({}, {'event': '1', **OPEN}, '2026-11-27'))

    def test_progress_counts_this_plan_and_starts_its_own_order(self):
        archive = History(None)
        archive.coverage['events'] = {'1': {'scope': 'available_results', 'snapshot_date': '2026-11-20'}, '2': {}}
        archive.coverage['batch'] = {'plan_sha256': 'an earlier plan', 'processed_order': ['2', '1']}
        plan = {'kind': 'refresh', 'as_of': '2026-11-27', 'deferred': [],
                'queue': [{'event': '1', 'recheck': True, **OPEN}, {'event': '3'}]}
        before = batch_coverage(archive, plan)
        self.assertEqual((before['attempted'], before['pending_events'], before['processed_order']), (0, ['1', '3'], []))
        archive.coverage['events']['1']['snapshot_date'] = '2026-11-27'
        after = batch_coverage(archive, plan)
        self.assertEqual((after['attempted'], after['pending_events'], after['processed_order']), (1, ['3'], ['1']))
        self.assertEqual((after['kind'], after['rechecked']), ('refresh', 1))
        self.assertNotIn('kind', batch_coverage(History(None), {'as_of': 'x', 'queue': [], 'deferred': []}))


def archive_with(**rows):
    archive = History(type('Records', (), {'records': {}})())
    for kind, items in rows.items():
        for row in items:
            archive.data[kind][row['id']] = row
    return archive


def checkpoint(event, **rows):
    return {'data': {kind: {row['id']: row for row in items} for kind, items in rows.items()}, 'requests': {},
            'coverage': {'events': {event: {}}, 'issues': []}, 'adapter_sha256': 'v1'}


class PublishedResultTests(unittest.TestCase):
    old = {'id': 'g1', 'event_id': 'ttscore-7', 'date': '2026-11-14', 'score1': '3', 'score2': '0'}
    other = {'id': 'g9', 'event_id': 'ttscore-8', 'date': '2026-11-14', 'score1': '3', 'score2': '1'}
    new = {'id': 'g2', 'event_id': 'ttscore-7', 'date': '2026-11-21', 'score1': '1', 'score2': '3'}

    def test_a_recheck_adds_results_and_keeps_published_ones(self):
        archive = archive_with(matches=[dict(self.old), dict(self.other)])
        merge_event(archive, checkpoint('7', matches=[{**self.old, 'round': 'relabelled'}, self.new]), '7')
        self.assertEqual(sorted(archive.data['matches']), ['g1', 'g2', 'g9'])
        self.assertNotIn('round', archive.data['matches']['g1'])  # the published row stays exactly as it was

    def test_a_result_the_source_no_longer_shows_stops_for_review(self):
        archive = archive_with(matches=[dict(self.old), dict(self.other)], fixtures=[{'id': 'f1', 'event_id': 'ttscore-7'}])
        with self.assertRaisesRegex(DataError, r'Event 7: 2 published record\(s\) are no longer in the source: f1, g1; .*accepted_source_changes'):
            merge_event(archive, checkpoint('7', matches=[self.new]), '7')
        self.assertIn('g1', archive.data['matches'])  # nothing was removed
        merge_event(archive, checkpoint('7', matches=[self.new]), '7', accepted={'g1', 'f1'})
        self.assertEqual((sorted(archive.data['matches']), archive.data['fixtures']), (['g2', 'g9'], {}))

    def test_a_result_the_source_changed_stops_for_review(self):
        changed = {**self.old, 'score2': '1'}
        archive = archive_with(matches=[dict(self.old)])
        with self.assertRaisesRegex(DataError, 'Event 7: published matches record g1 differs at the source .*accepted_source_changes'):
            merge_event(archive, checkpoint('7', matches=[changed]), '7')
        self.assertEqual(archive.data['matches']['g1']['score2'], '0')
        merge_event(archive, checkpoint('7', matches=[changed]), '7', accepted={'g1'})
        self.assertEqual(archive.data['matches']['g1']['score2'], '1')


class RefreshAuditTests(unittest.TestCase):
    """What a refresh plan may change, and nothing beyond it."""
    request = {'url': BASE+'/x', 'method': 'GET', 'form': None}

    def sample(self):
        evidence = {'k': {'request': self.request, 'retrieved_at': '2026-11-20T07:00:00+00:00', 'sha256': 'old', 'bytes': 1}}
        baseline = {kind: [] for kind in TYPES}
        baseline['events'] = [{'id': 'ttscore-1', 'name': 'League', 'end_date': '2027-02-28'}]
        baseline['matches'] = [{'id': 'g1', 'event_id': 'ttscore-1', 'date': '2026-11-14', 'score1': '3'}]
        baseline['meta'] = {'provenance': {'requests': evidence}}
        plan = {'kind': 'refresh', 'as_of': '2026-11-27', 'created_at': '2026-11-27T06:00:00+00:00', 'deferred': [],
                'queue': [{'event': '1', 'recheck': True, **OPEN}], 'catalog_changes': {'added': [], 'changed': []},
                'accepted_source_changes': []}
        current = copy.deepcopy(baseline)
        current['matches'].append({'id': 'g2', 'event_id': 'ttscore-1', 'date': '2026-11-21', 'score1': '3'})
        archive = History(None)
        archive.coverage['events'] = {'1': {'singles': 2, 'doubles': 0, 'fixtures': 0, 'issues': 0, 'categories_visited': 0,
                                            'categories_selected': 0, 'categories_discovered': 0, 'status': 'partial',
                                            'snapshot_date': '2026-11-27', **OPEN}}
        current['meta'] = {'provenance': {'coverage': archive.coverage, 'requests': copy.deepcopy(evidence)},
                           'season_coverage': {}, 'dataset_sha256': 'test'}
        return current, baseline, plan, archive

    def audited(self, current, baseline, plan, archive):
        batch_coverage(archive, plan)
        return audit(current, baseline, plan)

    def test_a_recheck_that_only_adds_results_passes(self):
        report = self.audited(*self.sample())
        self.assertEqual((report['checked'], report['pending'], report['source_evidence_superseded']), (1, 0, 0))

    def test_evidence_may_be_replaced_only_by_the_same_request_made_during_the_cycle(self):
        current, baseline, plan, archive = self.sample()
        fresh = current['meta']['provenance']['requests']['k']
        fresh.update(retrieved_at='2026-11-27T07:00:00+00:00', sha256='new')
        self.assertEqual(self.audited(current, baseline, plan, archive)['source_evidence_superseded'], 1)
        fresh['retrieved_at'] = '2026-11-27T05:59:59+00:00'  # before the cycle began
        with self.assertRaisesRegex(DataError, 'Baseline source evidence changed'):
            self.audited(current, baseline, plan, archive)
        fresh.update(retrieved_at='2026-11-27T07:00:00+00:00', request={**self.request, 'url': BASE+'/y'})
        with self.assertRaisesRegex(DataError, 'Baseline source evidence changed'):
            self.audited(current, baseline, plan, archive)
        current, baseline, plan, archive = self.sample()
        current['meta']['provenance']['requests']['k'].update(retrieved_at='2026-11-27T07:00:00+00:00', sha256='new')
        del plan['created_at']  # an archive plan never replaces evidence
        with self.assertRaisesRegex(DataError, 'Baseline source evidence changed'):
            self.audited(current, baseline, plan, archive)

    def test_listing_changes_must_be_the_ones_the_plan_records(self):
        current, baseline, plan, archive = self.sample()
        current['events'][0]['end_date'] = '2027-03-07'
        with self.assertRaisesRegex(DataError, r'Baseline events record changed: ttscore-1\.end_date'):
            self.audited(current, baseline, plan, archive)
        plan['catalog_changes']['changed'] = [{'event': '1', 'field': 'end_date', 'from': '2027-02-28', 'to': '2027-03-07'}]
        self.audited(current, baseline, plan, archive)
        current['events'][0]['name'] = 'Renamed'
        with self.assertRaisesRegex(DataError, r'ttscore-1\.name'):
            self.audited(current, baseline, plan, archive)

    def test_published_results_change_only_when_a_reviewer_accepted_it(self):
        for change in ('removed', 'rescored'):
            with self.subTest(change=change):
                current, baseline, plan, archive = self.sample()
                if change == 'removed':
                    current['matches'].pop(0)
                    archive.coverage['events']['1']['singles'] = 1
                else:
                    current['matches'][0]['score1'] = '2'
                with self.assertRaisesRegex(DataError, 'Baseline matches record (missing|changed): g1'):
                    self.audited(current, baseline, plan, archive)
                plan['accepted_source_changes'] = ['g1']
                self.audited(current, baseline, plan, archive)

    def test_a_competition_not_checked_again_yet_is_pending(self):
        current, baseline, plan, archive = self.sample()
        archive.coverage['events']['1']['snapshot_date'] = '2026-11-20'
        batch_coverage(archive, plan)
        with self.assertRaisesRegex(DataError, 'New matches appear for an unchecked competition'):
            audit(current, baseline, plan, allow_pending=True)
        current['matches'].pop()
        self.assertEqual(audit(current, baseline, plan, allow_pending=True)['pending'], 1)
        with self.assertRaisesRegex(DataError, '1 eligible competitions remain unchecked'):
            audit(current, baseline, plan)


def store(cache, path, body, form=None, when='2026-11-20T07:00:00+00:00'):
    """Write one response the way the collector's client caches it. Returns the request key."""
    request = {'url': BASE+path, 'method': 'POST' if form is not None else 'GET', 'form': form}
    key, data = digest(json.dumps(request, sort_keys=True).encode()), body.encode()
    cache.mkdir(parents=True, exist_ok=True)
    (cache/f'{key}.body').write_bytes(data)
    (cache/f'{key}.json').write_text(json.dumps({'request': request, 'retrieved_at': when, 'sha256': digest(data),
                                                 'bytes': len(data), 'status': 200}, ensure_ascii=False, indent=2)+'\n')
    return key


class CacheGenerationTests(unittest.TestCase):
    def test_published_evidence_is_found_in_whichever_cycle_retrieved_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp)/'first', Path(tmp)/'second'
            key = store(first, '/x', 'as it was')
            self.assertEqual(store(second, '/x', 'as it is now', when='2026-11-27T07:00:00+00:00'), key)
            record = lambda cache: {key: json.loads((cache/f'{key}.json').read_text())}  # noqa: E731
            self.assertEqual(audit_cache(record(first), [second, first]), 1)
            self.assertEqual(audit_cache(record(second), [second, first]), 1)
            self.assertEqual(audit_cache(record(first), first), 1)  # one folder, as before
            with self.assertRaisesRegex(DataError, 'Source cache differs from published evidence'):
                audit_cache(record(second), [first])
            (second/f'{key}.body').write_text('tampered')
            with self.assertRaisesRegex(DataError, 'Source cache differs from published evidence'):
                audit_cache(record(second), [second, first])


class RefreshPlanTests(unittest.TestCase):
    def plan(self, events, records, as_of='2026-11-27', leagues=()):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with (base/'events.csv').open('w', newline='') as target:
                writer = csv.writer(target)
                writer.writerow(['id', 'season', 'start_date', 'end_date'])
                writer.writerows(events)
            coverage = {'events': records, 'leagues': {ident: {} for ident in leagues}}
            (base/'provenance.json').write_text(json.dumps({'coverage': coverage}))
            return refresh.refresh_plan(base, as_of, '2026-11-27T06:00:00+00:00', {'added': [], 'changed': []}, {'as_of': 'earlier'})

    def test_only_open_and_new_competitions_are_queued(self):
        partial = {'scope': 'available_results', 'snapshot_date': '2026-11-20'}
        plan = self.plan([
            ('ttscore-1', '2025-26', '2025-09-01', '2026-03-01'),   # finished long ago: never again
            ('ttscore-2', '2026-27', '2026-09-01', '2027-02-28'),   # open when checked, still open
            ('ttscore-3', '2026-27', '2026-10-01', '2026-11-22'),   # open when checked, finished since
            ('ttscore-4', '2020-21', '', ''),                       # undated listing from an old season
            ('ttscore-5', '2026-27', '', ''),                       # undated listing of the current season
            ('ttscore-6', '2026-27', '2026-11-21', '2026-11-22'),   # new and finished
            ('ttscore-7', '2026-27', '2026-11-27', '2026-11-29'),   # new and under way
            ('ttscore-8', '2026-27', '2026-12-12', '2026-12-13'),   # not started
            ('ttscore-9', '2025-26', '2025-09-01', '2026-03-01'),   # the first league, imported before batches
            ('ttscore-10', '2026-27', '2026-11-20', '2026-11-27')], # ends on the cutoff day: still open
            {'1': {}, '2': partial, '3': partial, '4': partial, '5': partial, '10': partial}, leagues=['9', '2'])
        queued = {item['event']: item for item in plan['queue']}
        self.assertEqual(sorted(queued, key=int), ['2', '3', '5', '6', '7', '10'])
        self.assertEqual({k: v.get('scope', 'finished') for k, v in queued.items()},
                         {'2': 'available_results', '3': 'finished', '5': 'available_results', '6': 'finished',
                          '7': 'available_results', '10': 'available_results'})
        self.assertEqual({k for k, v in queued.items() if v.get('recheck')}, {'2', '3', '5', '10'})
        self.assertEqual(queued['5']['date_status'], 'undated')
        self.assertEqual(plan['deferred'], [{'event': '8', 'season': '2026-27', 'end_date': '2026-12-13', 'reason': 'not_started_by_cutoff'}])
        self.assertEqual((plan['kind'], plan['schema_version'], plan['accepted_source_changes']), ('refresh', 3, []))
        self.assertTrue(plan['previous_plan_sha256'])
        # Every queued item is unchecked under its own plan, so the collector will process it.
        records = {'1': {}, '2': partial, '3': partial, '5': partial, '10': partial}
        self.assertFalse(any(checked_in_plan(records.get(i['event']), i, plan['as_of']) for i in plan['queue']))

    def test_a_finished_competition_is_checked_again_while_results_can_still_go_up_late(self):
        some, none, due = {'singles': 9}, {'singles': 0, 'doubles': 0, 'fixtures': 0}, {'singles': 9, 'scope': refresh.RECHECK_DUE}
        events = [
            ('ttscore-1', '2026-27', '2026-10-30', '2026-10-30'),  # 28 days before the cutoff: the last time
            ('ttscore-2', '2026-27', '2026-10-29', '2026-10-29'),  # 29 days: settled
            ('ttscore-3', '2026-27', '2026-09-20', '2026-09-20'),  # long over, but it never showed a result
            ('ttscore-4', '2025-26', '2026-03-01', '2026-03-01'),  # the same in an earlier season: left alone
            ('ttscore-5', '2026-27', '2026-09-20', '2026-12-06'),  # its dates moved: under way again
            ('ttscore-6', '2026-27', '2026-12-05', '2026-12-06'),  # its dates moved: not started
            ('ttscore-7', '2026-27', '2026-09-20', '2026-09-20'),  # due since an earlier cycle that set it aside
            ('ttscore-8', '2026-27', '', '')]                      # its dates are gone: nothing to go by
        plan = self.plan(events, {'1': some, '2': some, '3': none, '4': none, '5': some, '6': some, '7': due, '8': none})
        self.assertEqual({i['event']: i.get('scope', 'finished') for i in plan['queue']},
                         {'1': 'finished', '3': 'finished', '5': 'available_results', '7': 'finished'})
        self.assertTrue(all(i['recheck'] and i['late'] for i in plan['queue']))
        self.assertEqual(plan['deferred'], [])
        self.assertIn('  4 finished competition(s) checked again for late results', refresh.describe(plan))
        self.assertIn('  0 competition(s) checked before and still open at that time', refresh.describe(plan))


def grid(*events):
    cards = ''.join(f'<a href="{BASE}/customer/24/event/{ident}"><h4>{name}</h4><h6>{dates}</h6><h6>Hall</h6></a>'
                    for ident, name, dates in events)
    return f'<div class="grid">{cards}</div>'


def sheet(game, row, home_wins):
    entry = {'ID': row, 'Home': '11', 'Away': '12', 'Home_2': '-1', 'Away_2': '-1', 'Countable': '1', 'Winsets': '3',
             'Score': '3-0' if home_wins else '0-3', 'Winner': '11' if home_wins else '12'}
    for i in range(1, 8):
        entry.update({f'{i}H': ('11' if home_wins else '5') if i <= 3 else '0', f'{i}A': ('5' if home_wins else '11') if i <= 3 else '0'})
    return json.dumps({'data': [{'team_games': entry, 'homep_1': {'AM': '111', 'FirstName': 'A', 'LastName': 'Test'},
                                 'awayp_1': {'AM': '112', 'FirstName': 'B', 'LastName': 'Test'}}]})


class Source:
    """A synthetic TTScore: two leagues, written into a cache folder as it looked at one moment."""
    LISTING = {'9': ('2026-27', [('1', 'Open League', '01/09/26-28/02/27')]),
               '8': ('2025-26', [('2', 'Past League', '01/09/25-28/02/26')])}

    def __init__(self, cache, when, listing=None):
        self.cache, self.when, self.listing = cache, when, listing or self.LISTING
        self.put('/robots.txt', 'User-agent: *\nAllow: /\n')
        self.put('/customer/24', '<a href="customer_events.php?customer=24">Events</a>')
        seasons = ''.join(f'<option value="{value}">{label}</option>' for value, (label, _) in self.listing.items())
        self.put('/customer_events.php?customer=24', f'<select name="select-season"><option value="">All</option>{seasons}</select>')
        self.put('/customer_events.php', grid(*(e for _, events in self.listing.values() for e in events)),
                 {'customer': '24', 'season': '', 'getStats': '1'})
        for value, (_, events) in self.listing.items():
            self.put('/customer_events.php', grid(*events), {'customer': '24', 'season': value, 'getStats': '1'})

    def put(self, path, body, form=None):
        return store(self.cache, path, body, form, self.when)

    def league(self, event, group, fixtures, table, sheets, detail=True):
        """fixtures: [(game, 'yy-mm-dd', score)]; sheets: {game: (row id, home wins)} to write this time."""
        link = f'{BASE}/tournament_groups_league.php?event={event}&customer=24'
        self.put(f'/customer/24/event/{event}', f"<a onclick=\"loadQueryResults('{link}')\">League</a>")
        self.put(f'/tournament_groups_league.php?event={event}&customer=24',
                 '<select name="agecategoryid_league"><option value="5">Men</option></select>')
        self.put('/tournament_groups_league.php', test_standings.table(group, table),
                 {'event': event, 'customer': '24', 'getStats': '1', 'agecategoryid_league': '5'})
        rows = ''.join(f'<tr id="game-{game}"><td>1</td><td>{day} / 12:00</td><td>1</td><td>Club A - Club B</td><td></td><td>{score}</td></tr>'
                       for game, day, score in fixtures)
        self.put(f'/tournament_groups_league.php?group={group}&customer=24', f'<table class="scheduleTable">{rows}</table>')
        if fixtures and detail:
            first = fixtures[0][0]
            self.put(f'/game-team.php?game={first}&customer=24', f'<a href="/admin/ajax/team_games.php?game={first}">sheet</a>')
        for game, (row, home_wins) in sheets.items():
            self.put(f'/admin/ajax/team_games.php?game={game}&customer=24', sheet(game, row, home_wins))


def rows(folder, kind):
    with (folder/f'{kind}.csv').open(encoding='utf-8', newline='') as source:
        return {row['id']: row for row in csv.DictReader(source)}


class CycleFixture(unittest.TestCase):
    """A published archive and source pages in temporary folders, for cycles run offline."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.published, self.standings = self.root/'published', self.root/'standings'
        (self.root/'README.md').write_text('# Test\n\n## Current coverage\n\nold\n\n## Use and build\n\nrest\n')

    def tearDown(self):
        self.tmp.cleanup()

    def cycle(self, as_of):
        return refresh.Cycle(as_of, destination=self.published, readme=self.root/'README.md', plan_path=self.root/'plan.json',
                             cycles=self.root/'cycles', first_cache=self.root/'no-first-cache', pause=self.root/'pause',
                             clock=lambda: f'{as_of}T06:00:00+00:00')

    def run_cycle(self, cycle):
        plan = refresh.prepare(cycle, offline=True)
        seeded = refresh.collect(cycle, plan, offline=True)
        summary = refresh.release(cycle)
        refresh.refresh_standings(cycle, plan, folder=self.standings)
        return plan, seeded, summary

    TABLE = [(1, 'Club A - Club A', 1, 0, 0, 3), (2, 'Club B - Club B', 0, 1, 0, 1)]

    def first_cycle(self, fixtures=(('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-0')), sheets=None):
        """20 November: the open league has played one of its two fixtures; the past league is complete."""
        cycle = self.cycle('2026-11-20')
        source = Source(cycle.cache, '2026-11-20T07:00:00+00:00')
        source.league('1', '77', list(fixtures), self.TABLE, sheets or {'101': ('1001', True)})
        source.league('2', '88', [('201', '26-01-10', '1-0')],
                      [(1, 'Club A - Club A', 1, 0, 0, 3), (2, 'Club B - Club B', 0, 1, 0, 1)], {'201': ('2001', True)})
        listing = Importer(Client(cycle.cache, offline=True))
        listing.catalog()
        with open(self.root/'export.log', 'w') as log, __import__('contextlib').redirect_stdout(log):
            listing.export(self.published)
        return cycle, self.run_cycle(cycle)

    def second_cycle(self, fixtures=(('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-1')), as_of='2026-11-27'):
        """A week later the second fixture is played. Only its sheet is new at the source."""
        cycle = self.cycle(as_of)
        source = Source(cycle.cache, f'{as_of}T07:00:00+00:00')
        source.league('1', '77', list(fixtures), [(1, 'Club A - Club A', 1, 1, 0, 4), (2, 'Club B - Club B', 1, 1, 0, 4)],
                      {'102': ('1002', False)})
        return cycle


class RefreshCycleTests(CycleFixture):
    """Three cycles end to end, offline, with the real collector, audit, replay and promotion."""

    def test_the_first_check_takes_an_open_league_as_far_as_its_cutoff(self):
        cycle, (plan, seeded, summary) = self.first_cycle()
        self.assertEqual([(i['event'], i.get('scope', 'finished'), i.get('recheck', False)) for i in plan['queue']],
                         [('2', 'finished', False), ('1', 'available_results', False)])
        self.assertEqual(seeded, 0)
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-201'])
        self.assertEqual(sorted(rows(self.published, 'matches')), ['ttscore-team-game-1001', 'ttscore-team-game-2001'])
        self.assertEqual((summary['checked'], summary['pending']), (2, 0))
        self.assertEqual(len(rows(self.standings, 'standings')), 4)

    def test_a_refresh_adds_the_new_fixture_and_keeps_everything_published(self):
        first, _ = self.first_cycle()
        before = {kind: rows(self.published, kind) for kind in ('matches', 'fixtures', 'players', 'clubs')}
        past_table = {k: v for k, v in rows(self.standings, 'standings').items() if v['event_id'] == 'ttscore-2'}
        cycle = self.second_cycle()
        plan, seeded, summary = self.run_cycle(cycle)
        self.assertEqual([(i['event'], i['scope'], i['recheck']) for i in plan['queue']], [('1', 'available_results', True)])
        self.assertEqual(seeded, 1)  # the sheet behind the published fixture was not requested again
        self.assertEqual(cycle.found, {'leagues': 1, 'lists': 1, 'changed_lists': 1, 'quiet': [], 'tables': ['1']})
        self.assertEqual(refresh.whats_new(cycle, plan, {'snapshots_added': 1, 'updated': [{}, {}]}),
                         ['1 new singles', '1 new team fixtures', 'standings of 1 league(s)', '1 new official ranking list(s)',
                          '2 official ranking list(s) updated at the source'])
        key = refresh.sheet_key('101')
        self.assertEqual((cycle.cache/f'{key}.json').read_text(), (first.cache/f'{key}.json').read_text())
        after = {kind: rows(self.published, kind) for kind in before}
        for kind, published in before.items():
            for ident, row in published.items():
                self.assertEqual(after[kind][ident], row, f'{kind} {ident}')
        self.assertEqual(sorted(set(after['fixtures'])-set(before['fixtures'])), ['ttscore-game-102'])
        self.assertEqual(after['matches']['ttscore-team-game-1002']['winner_id'], 'httf-112')
        report = json.loads(next(cycle.releases.glob('*/audit.json')).read_text())
        self.assertEqual((report['checked'], report['offline_replayed_competitions']), (1, 1))
        self.assertGreater(report['source_evidence_superseded'], 0)  # the listing and the league pages were read again
        self.assertEqual(report['previous_release_preserved']['matches'], 2)
        manifest = json.loads((self.published/'provenance.json').read_text())
        record = manifest['coverage']['events']['1']
        self.assertEqual((record['snapshot_date'], record['singles'], record['fixtures']), ('2026-11-27', 2, 2))
        self.assertEqual(manifest['requests'][key]['retrieved_at'], '2026-11-20T07:00:00+00:00')  # carried forward as retrieved
        self.assertEqual((manifest['coverage']['batch']['kind'], manifest['coverage']['batch']['rechecked']), ('refresh', 1))
        readme = (self.root/'README.md').read_text()
        self.assertIn('The latest refresh checked **1 of 1 competitions**', readme)
        self.assertIn('## Use and build\n\nrest\n', readme)
        table = rows(self.standings, 'standings')
        self.assertEqual({k: v for k, v in table.items() if v['event_id'] == 'ttscore-2'}, past_table)  # other leagues untouched
        self.assertEqual({(v['points'], v['as_of']) for v in table.values() if v['event_id'] == 'ttscore-1'}, {('4', '2026-11-27')})
        # Running the finished steps again changes nothing.
        again = self.run_cycle(cycle)
        self.assertEqual((again[1], again[2]['counts']), (0, summary['counts']))
        self.assertEqual({kind: rows(self.published, kind) for kind in before}, after)

    def test_a_competition_whose_published_fixture_has_left_the_source_is_set_aside_for_review(self):
        self.first_cycle()
        self.run_cycle(self.second_cycle())
        published = {kind: (self.published/f'{kind}.csv').read_bytes() for kind in ('matches', 'fixtures')}
        cycle = self.second_cycle(fixtures=(('102', '26-11-21', '0-1'),), as_of='2026-12-04')
        plan = refresh.prepare(cycle, offline=True)
        refresh.collect(cycle, plan, offline=True)
        self.assertEqual([item['event'] for item in cycle.set_aside], ['1'])
        self.assertRegex(cycle.set_aside[0]['reason'], r'Event 1: 2 published record\(s\) are no longer in the source: '
                                                       'ttscore-game-101, ttscore-team-game-1001; .*accepted_source_changes')
        self.assertEqual(refresh.whats_new(cycle, plan), [])  # nothing is published from it
        told = refresh.issues(cycle, plan)
        self.assertEqual([(item['key'], item['level']) for item in told], [('changed:1', 'act')], 'a person must look at it every time')
        self.assertIn('list their ids in data/accepted-source-changes.json, and the next run applies them.', told[0]['text'])
        self.assertEqual({kind: (self.published/f'{kind}.csv').read_bytes() for kind in published}, published)
        plan['accepted_source_changes'] = ['ttscore-game-101', 'ttscore-team-game-1001']
        (self.root/'plan.json').write_text(json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2)+'\n')
        plan, _, summary = self.run_cycle(cycle)
        self.assertEqual(plan['accepted_source_changes'], ['ttscore-game-101', 'ttscore-team-game-1001'])
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-102', 'ttscore-game-201'])
        self.assertEqual(sorted(rows(self.published, 'matches')), ['ttscore-team-game-1002', 'ttscore-team-game-2001'])

    def test_listing_changes_are_recorded_and_a_delisted_competition_is_kept_and_reported(self):
        self.first_cycle()
        cycle = self.cycle('2026-11-27')
        listing = {'9': ('2026-27', [('1', 'Open League', '01/09/26-07/03/27'), ('3', 'New Cup', '12/12/26-13/12/26')]),
                   '8': ('2025-26', [('2', 'Past League', '01/09/25-28/02/26')])}
        source = Source(cycle.cache, '2026-11-27T07:00:00+00:00', listing)
        source.league('1', '77', [('101', '26-11-14', '1-0')], [(1, 'Club A - Club A', 1, 0, 0, 3), (2, 'Club B - Club B', 0, 1, 0, 1)], {})
        plan, _, _ = self.run_cycle(cycle)
        self.assertEqual(plan['catalog_changes'], {'added': ['3'], 'changed': [{'event': '1', 'field': 'end_date', 'from': '2027-02-28', 'to': '2027-03-07'}]})
        self.assertEqual(refresh.whats_new(cycle, plan), ['1 new listing(s)', '1 changed listing field(s)'])
        self.assertEqual([d['event'] for d in plan['deferred']], ['3'])
        events = rows(self.published, 'events')
        self.assertEqual((events['ttscore-1']['end_date'], events['ttscore-3']['name']), ('2027-03-07', 'New Cup'))
        # A week later the new cup is no longer listed. The refresh goes on; the cup stays as archived and is reported.
        gone = self.cycle('2026-12-04')
        Source(gone.cache, '2026-12-04T07:00:00+00:00', {'9': ('2026-27', [('1', 'Open League', '01/09/26-07/03/27')]),
                                                         '8': ('2025-26', [('2', 'Past League', '01/09/25-28/02/26')])})
        plan = refresh.prepare(gone, offline=True)
        self.assertEqual(plan['catalog_changes'], {'added': [], 'changed': [], 'delisted': ['3']})
        self.assertEqual([(d['event'], d['reason']) for d in plan['deferred']], [('3', 'no_longer_listed')])
        self.assertEqual([i['event'] for i in plan['queue']], ['1'])
        self.assertEqual(rows(gone.base, 'events')['ttscore-3']['name'], 'New Cup')
        self.assertIn('  No longer in the public listing, kept as archived: 3', refresh.describe(plan))
        self.assertEqual(refresh.issues(gone, plan), [{'key': 'delisted:3', 'level': 'once',
                                                       'text': "Competition 3 is no longer in the source's public listing; it is kept as archived."}])
        self.assertEqual(refresh.whats_new(type('C', (), {'base': gone.base, 'staged': gone.base, 'found': None})(), plan), [])

    def test_a_league_with_nothing_new_costs_no_sheet_and_leaves_no_trace(self):
        # 103 was played, but its sheet disagrees with the listed score, so the fixture is not published.
        played = (('101', '26-11-14', '1-0'), ('103', '26-11-15', '1-0'), ('102', '26-11-21', '0-0'))
        first, _ = self.first_cycle(played, {'101': ('1001', True), '103': ('1003', False)})
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-201'])
        published = {p.name: p.read_bytes() for p in self.published.iterdir()}
        plan_before = (self.root/'plan.json').read_bytes()
        # A week later the league shows exactly the same pages. The cycle's cache holds neither the published sheet
        # nor the page that shows sheets are public. It does hold the sheet of 103: a fixture listed as played and
        # not published may have been half entered the last time, so its sheet is always read again.
        cycle = self.cycle('2026-11-27')
        Source(cycle.cache, '2026-11-27T07:00:00+00:00').league('1', '77', list(played), self.TABLE, {'103': ('1003', False)}, detail=False)
        plan = refresh.prepare(cycle, offline=True)
        self.assertNotEqual((self.root/'plan.json').read_bytes(), plan_before)
        seeded = refresh.collect(cycle, plan, offline=True)
        self.assertEqual(cycle.found, {'leagues': 1, 'lists': 1, 'changed_lists': 0, 'tables': [], 'quiet': ['101', '103', '102']})
        self.assertEqual((seeded, cycle.set_aside), (2, []))  # the published sheet and the page that shows sheets are public
        for key in (refresh.sheet_key('101'), refresh.detail_key('101')):
            self.assertEqual((cycle.cache/f'{key}.json').read_text(), (first.cache/f'{key}.json').read_text())
        again = json.loads((cycle.cache/f"{refresh.sheet_key('103')}.json").read_text())
        self.assertEqual(again['retrieved_at'], '2026-11-27T07:00:00+00:00')
        self.assertEqual(refresh.whats_new(cycle, plan), [])
        refresh.abandon(cycle, {'requests': 9, 'result': 'nothing new'})
        self.assertFalse(cycle.folder.exists())
        self.assertEqual((self.root/'plan.json').read_bytes(), plan_before)
        self.assertEqual({p.name: p.read_bytes() for p in self.published.iterdir()}, published)
        self.assertEqual(json.loads((self.root/'cycles'/'checks.log').read_text()),
                         {'as_of': '2026-11-27', 'checked_at': '2026-11-27T06:00:00+00:00', 'requests': 9, 'result': 'nothing new'})
        # The next real cycle is unaffected: it starts from the same published archive.
        later = self.second_cycle(fixtures=(('101', '26-11-14', '1-0'), ('103', '26-11-15', '1-0'), ('102', '26-11-21', '0-1')), as_of='2026-11-28')
        Source(later.cache, '2026-11-28T07:00:00+00:00').put('/admin/ajax/team_games.php?game=103&customer=24', sheet('103', '1003', False))
        plan, seeded, _ = self.run_cycle(later)
        self.assertEqual(seeded, 1)  # under a changed list only the published sheet is carried; 103 was read again
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-102', 'ttscore-game-201'])

    def test_a_league_that_finished_counts_as_news_even_without_new_results(self):
        cycle = type('C', (), {'found': None})()
        cycle.base = cycle.staged = self.published
        self.first_cycle()
        self.assertEqual(refresh.whats_new(cycle, {'queue': [{'event': '1', 'recheck': True}], 'catalog_changes': {}}),
                         ['1 competition(s) finished'])
        self.assertEqual(refresh.whats_new(cycle, {'queue': [{'event': '1', 'recheck': True, **OPEN}]}), [])

    LATE = {'9': ('2026-27', [('1', 'Open League', '01/09/26-28/02/27'), ('3', 'Weekend Cup', '14/11/26-15/11/26')])}

    def with_a_cup(self, as_of, open_score, cup, sheets):
        """A cycle in which the open league (1) and a cup that ended on 15 November (3) look as given."""
        cycle = self.cycle(as_of)
        source = Source(cycle.cache, f'{as_of}T07:00:00+00:00', self.LATE)
        source.league('1', '77', [('101', '26-11-14', '1-0'), ('102', '26-11-21', open_score)], self.TABLE,
                      {'101': ('1001', True), '102': ('1002', False)})
        source.league('3', '99', cup, self.TABLE, sheets)
        return cycle

    def cup_without_results(self):
        """20 November: the cup is over and its fixtures are listed, but no result has been entered."""
        first = self.with_a_cup('2026-11-20', '0-0', [('301', '26-11-14', '0-0'), ('302', '26-11-15', '0-0')], {})
        listing = Importer(Client(first.cache, offline=True))
        listing.catalog()
        with open(self.root/'export.log', 'w') as log, __import__('contextlib').redirect_stdout(log):
            listing.export(self.published)
        self.run_cycle(first)
        return self.cup_record()

    def cup_record(self):
        return json.loads((self.published/'provenance.json').read_text())['coverage']['events']['3']

    def test_results_entered_after_a_competition_was_checked_as_finished_are_picked_up(self):
        record = self.cup_without_results()
        self.assertEqual((record.get('scope'), record['fixtures'], record['singles']), (None, 0, 0))
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101'])
        # A week later the cup's first result is up; the open league has nothing new.
        cycle = self.with_a_cup('2026-11-27', '0-0', [('301', '26-11-14', '1-0'), ('302', '26-11-15', '0-0')], {'301': ('3001', True)})
        plan, _, summary = self.run_cycle(cycle)
        self.assertEqual([(i['event'], i.get('scope'), i.get('late')) for i in plan['queue']], [('3', None, True), ('1', 'available_results', None)])
        self.assertEqual(refresh.whats_new(cycle, plan), ['1 new singles', '1 new team fixtures'])
        self.assertEqual((cycle.set_aside, summary['pending'], summary['checked']), ([], 0, 2))
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-301'])
        record = self.cup_record()
        self.assertEqual((record.get('scope'), record['fixtures']), (None, 1))  # a complete check again, without the mark
        self.assertEqual(json.loads(next(cycle.releases.glob('*/audit.json')).read_text())['offline_replayed_competitions'], 2)
        # The next week it is asked again and shows the same: that is no news, so the cycle would be dropped.
        cycle = self.with_a_cup('2026-12-04', '0-0', [('301', '26-11-14', '1-0'), ('302', '26-11-15', '0-0')], {})
        plan = refresh.prepare(cycle, offline=True)
        refresh.verify_base(cycle)
        refresh.collect(cycle, plan, offline=True)
        self.assertEqual(([i['event'] for i in plan['queue']], cycle.set_aside), (['3', '1'], []))
        self.assertEqual(refresh.whats_new(cycle, plan), [])
        refresh.abandon(cycle, {'requests': 9, 'result': 'nothing new'})
        # A month after its last day it is settled and costs nothing more.
        cycle = self.with_a_cup('2026-12-14', '0-0', [('301', '26-11-14', '1-0'), ('302', '26-11-15', '0-0')], {})
        self.assertEqual([i['event'] for i in refresh.prepare(cycle, offline=True)['queue']], ['1'])

    def test_a_late_check_that_is_set_aside_changes_no_result_and_is_asked_for_again(self):
        self.cup_without_results()
        self.run_cycle(self.with_a_cup('2026-11-27', '0-0', [('301', '26-11-14', '1-0'), ('302', '26-11-15', '0-0')], {'301': ('3001', True)}))
        cup = {kind: {k: v for k, v in rows(self.published, kind).items() if v['event_id'] == 'ttscore-3'} for kind in ('matches', 'fixtures')}
        # The cup's published fixture is gone from the source in the week the open league has a new result.
        cycle = self.with_a_cup('2026-12-13', '0-1', [('302', '26-11-15', '0-0')], {})
        plan, _, summary = self.run_cycle(cycle)
        self.assertEqual(([i['event'] for i in cycle.set_aside], summary['pending']), (['3'], 1))
        self.assertEqual([(i['key'], i['level']) for i in refresh.issues(cycle, plan)], [('changed:3', 'act')])
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-102', 'ttscore-game-301'])
        self.assertEqual({kind: {k: v for k, v in rows(self.published, kind).items() if v['event_id'] == 'ttscore-3'} for kind in cup}, cup)
        self.assertEqual(self.cup_record()['scope'], refresh.RECHECK_DUE)
        # Its 28 days are over by the next cycle. It is still due, and a check that succeeds settles it.
        cycle = self.with_a_cup('2026-12-20', '0-1', [('301', '26-11-14', '1-0'), ('302', '26-11-15', '0-1')], {'302': ('3002', False)})
        plan, _, summary = self.run_cycle(cycle)
        self.assertEqual(([i['event'] for i in plan['queue']], cycle.set_aside, summary['pending']), (['3', '1'], [], 0))
        self.assertIn('ttscore-game-302', rows(self.published, 'fixtures'))
        self.assertNotIn('scope', self.cup_record())
        cycle = self.with_a_cup('2026-12-27', '0-1', [('301', '26-11-14', '1-0'), ('302', '26-11-15', '0-1')], {})
        self.assertEqual([i['event'] for i in refresh.prepare(cycle, offline=True)['queue']], ['1'])

    def test_a_finished_competition_that_left_the_listing_is_not_asked_for_late_results(self):
        self.cup_without_results()
        cycle = self.cycle('2026-11-27')
        Source(cycle.cache, '2026-11-27T07:00:00+00:00', {'9': ('2026-27', [('1', 'Open League', '01/09/26-28/02/27')])})
        plan = refresh.prepare(cycle, offline=True)
        self.assertEqual(([i['event'] for i in plan['queue']], plan['catalog_changes']['delisted']), (['1'], ['3']))
        self.assertNotIn('scope', json.loads((cycle.base/'provenance.json').read_text())['coverage']['events']['3'])

    TWO = {'9': ('2026-27', [('1', 'League One', '01/09/26-28/02/27'), ('3', 'League Three', '01/09/26-28/02/27')])}

    def two_leagues(self, cycle, when, score, sheets):
        source = Source(cycle.cache, when, self.TWO)
        source.league('1', '77', [('101', '26-11-14', '1-0')], self.TABLE, {'101': ('1001', True)})
        source.league('3', '99', [('301', '26-11-14', '1-0'), ('302', '26-11-21', score)], self.TABLE, sheets)

    def test_one_unreadable_competition_is_set_aside_and_the_others_are_published(self):
        first = self.cycle('2026-11-20')
        self.two_leagues(first, '2026-11-20T07:00:00+00:00', '0-0', {'301': ('3001', True)})
        listing = Importer(Client(first.cache, offline=True))
        listing.catalog()
        with open(self.root/'export.log', 'w') as log, __import__('contextlib').redirect_stdout(log):
            listing.export(self.published)
        self.run_cycle(first)
        # A week later League Three has a new result, and a page of League One cannot be read.
        cycle = self.cycle('2026-11-27')
        self.two_leagues(cycle, '2026-11-27T07:00:00+00:00', '0-1', {'302': ('3002', False)})
        lost = refresh.request_key('/tournament_groups_league.php?group=77&customer=24')
        for suffix in ('.json', '.body'):
            (cycle.cache/f'{lost}{suffix}').unlink()
        plan, _, summary = self.run_cycle(cycle)
        self.assertEqual([item['event'] for item in cycle.set_aside], ['1'])
        self.assertIn('Offline cache miss: GET /tournament_groups_league.php?group=77', cycle.set_aside[0]['reason'])
        self.assertEqual(cycle.found['leagues'], 1)  # the survey read the one league it could
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-301', 'ttscore-game-302'])
        self.assertEqual((summary['checked'], summary['pending']), (1, 1))
        batch = json.loads((self.published/'provenance.json').read_text())['coverage']['batch']
        self.assertEqual((batch['pending_events'], batch['processed_order']), (['1'], ['3']))
        self.assertEqual(refresh.whats_new(cycle, plan), ['1 new singles', '1 new team fixtures'])
        told = refresh.issues(cycle, plan)
        self.assertEqual([(item['key'], item['level']) for item in told], [('unreadable:1', 'act')])
        self.assertRegex(told[0]['text'], r'^Competition 1 could not be checked and stays as archived: .*Offline cache miss')
        self.assertIn('checked **1 of 2 competitions**', (self.root/'README.md').read_text())
        # The league that was set aside is asked for again by the next cycle; nothing about it was lost.
        later = self.cycle('2026-12-04')
        self.two_leagues(later, '2026-12-04T07:00:00+00:00', '0-1', {})
        plan, _, summary = self.run_cycle(later)
        self.assertEqual(([i['event'] for i in plan['queue']], later.set_aside, summary['pending']), (['1', '3'], [], 0))

    def collector_that_reports(self, cycle, *states):
        """Stands in for the collector process: each call leaves the next state file and ends well."""
        pending, calls = list(states), []

        def process(command, **kwargs):
            calls.append(command)
            cycle.state.write_text(json.dumps(pending.pop(0)))
            return type('Done', (), {'returncode': 0})()
        return process, calls

    def test_competitions_the_source_did_not_answer_for_are_asked_again_before_being_set_aside(self):
        cycle, said = self.cycle('2026-11-27'), []
        cycle.folder.mkdir(parents=True)
        plan = {'queue': [{'event': '1'}, {'event': '3'}]}
        silent = {'event': '1', 'reason': 'could not be read', 'detail': 'Traceback ...\nttscore.SourceAccessError: Network retrieval failed: /customer/24/event/1'}
        finished = lambda pending, *aside: {'state': 'batch_finished', 'coverage': {'pending': pending}, **({'set_aside': list(aside)} if aside else {})}  # noqa: E731
        process, calls = self.collector_that_reports(cycle, finished(1, silent), finished(0))
        with patch.object(refresh.subprocess, 'run', process), patch.object(refresh, 'say', said.append), patch.object(refresh.time, 'sleep', lambda s: None):
            refresh.collect(cycle, plan, offline=True, recheck_sheets=True, retries=2, retry_wait=10)
        self.assertEqual((len(calls), cycle.set_aside), (2, []))
        self.assertIn('--keep-going', [str(part) for part in calls[0]])
        self.assertEqual(said, ['  The source did not answer; trying again in 10 minutes (1/2).'])
        # Still silent after the last try: set aside with that reason, while the other competition counts.
        process, calls = self.collector_that_reports(cycle, finished(1, silent), finished(1, silent))
        with patch.object(refresh.subprocess, 'run', process), patch.object(refresh, 'say', said.append), patch.object(refresh.time, 'sleep', lambda s: None):
            refresh.collect(cycle, plan, offline=True, recheck_sheets=True, retries=1, retry_wait=0)
        self.assertEqual(cycle.set_aside, [{'event': '1', 'reason': 'the source did not answer'}])
        # When it answers for none of them, nothing was checked: that is an outage, not a result.
        other = {**silent, 'event': '3'}
        process, calls = self.collector_that_reports(cycle, finished(2, silent, other))
        with patch.object(refresh.subprocess, 'run', process), patch.object(refresh, 'say', said.append), \
                self.assertRaisesRegex(refresh.SourceUnavailable, 'did not answer for any of the 2 queued'):
            refresh.collect(cycle, plan, offline=True, recheck_sheets=True, retries=0, retry_wait=0)
        # Competitions left over without having been set aside: the collector was paused.
        process, calls = self.collector_that_reports(cycle, finished(2))
        with patch.object(refresh.subprocess, 'run', process), self.assertRaisesRegex(DataError, '2 competition\\(s\\) still queued'):
            refresh.collect(cycle, plan, offline=True, recheck_sheets=True, retries=0, retry_wait=0)

    def test_records_a_reviewer_accepted_are_carried_into_every_plan(self):
        self.first_cycle()
        self.run_cycle(self.second_cycle())
        cycle = self.second_cycle(fixtures=(('102', '26-11-21', '0-1'),), as_of='2026-12-04')
        cycle.accepted = self.root/'accepted.json'
        cycle.accepted.write_text(json.dumps({'version': 1, 'records': [
            {'id': 'ttscore-team-game-1001', 'reviewed': '2026-12-03', 'evidence': 'the fixture was annulled'},
            {'id': 'ttscore-game-101', 'reviewed': '2026-12-03', 'evidence': 'the fixture was annulled'}]}))
        plan, _, _ = self.run_cycle(cycle)
        self.assertEqual((plan['accepted_source_changes'], cycle.set_aside), (['ttscore-game-101', 'ttscore-team-game-1001'], []))
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-102', 'ttscore-game-201'])
        self.assertEqual(refresh.accepted_changes(self.root/'absent.json'), [])
        cycle.accepted.write_text(json.dumps({'version': 2, 'records': []}))
        with self.assertRaisesRegex(DataError, 'accepted.json: expected version 1'):
            refresh.accepted_changes(cycle.accepted)

    def test_a_cycle_that_looks_like_a_fault_at_the_source_stops_before_anything_is_written(self):
        self.first_cycle()
        cycle = self.second_cycle()
        plan = refresh.prepare(cycle, offline=True)
        refresh.collect(cycle, plan, offline=True)
        self.assertEqual(refresh.unusual(cycle, plan), [])
        with patch.object(refresh, 'MAX_NEW_RESULTS', 1):
            self.assertEqual(refresh.unusual(cycle, plan), ['2 new results in one cycle'])
        plan['catalog_changes']['delisted'] = ['4', '5', '6', '7']
        self.assertEqual(refresh.unusual(cycle, plan), ["4 competitions left the source's public listing at once (first 4)"])
        plan['catalog_changes']['delisted'] = ['4', '5', '6']
        self.assertEqual(refresh.unusual(cycle, plan), [], 'a few at a time is ordinary')

    def test_a_cycle_started_in_the_same_second_as_the_last_plan_gets_its_own_plan(self):
        # Timestamps have whole seconds: a quick run can start the next cycle in the second the last plan was made.
        self.first_cycle()
        cycle = self.second_cycle()
        cycle.clock = lambda: '2026-11-20T06:00:00+00:00'
        plan = refresh.prepare(cycle, offline=True)
        self.assertEqual(plan['as_of'], '2026-11-27', "the earlier cycle's plan is not taken for this one")
        refresh.collect(cycle, plan, offline=True)
        self.assertEqual(sorted(rows(cycle.staged, 'fixtures')), ['ttscore-game-101', 'ttscore-game-102', 'ttscore-game-201'])

    def test_a_cycle_cannot_reach_back_before_the_last_check(self):
        self.first_cycle()
        with self.assertRaisesRegex(DataError, 'already checked through 2026-11-20'):
            refresh.prepare(self.cycle('2026-11-19'))

    def test_a_finished_cycle_keeps_its_evidence_and_drops_working_copies(self):
        cycle, _ = self.first_cycle()
        refresh.tidy(cycle)
        self.assertEqual(sorted(p.name for p in cycle.folder.iterdir() if p.name != 'refresh.log'),
                         ['audit.json', 'cache', 'cycle.json', 'plan.json', 'state.json'])
        self.assertEqual(json.loads((cycle.folder/'plan.json').read_text())['as_of'], '2026-11-20')


class RefreshCommandTests(CycleFixture):
    """refresh.run() and its neighbours on the same offline cycles. The collector, the audit and the promotion are the
    real ones, working in the temporary folders; the site checks, Git and GitHub are stand-ins, because the real ones
    would rebuild, test, commit and push this very checkout."""

    def run_command(self, cycle, *, frontend=0, staged_as='abc1234def', **options):
        real_script, real_process = refresh.Cycle.run, refresh.subprocess.run
        self.checks, self.said, self.git_calls = [], [], []

        def script(this, *command):
            name = Path(str(command[0])).name
            if name in ('check_reproducible_build.py', '-m'):
                self.checks.append(' '.join(str(part) for part in command[:2]) if name == '-m' else name)
                return ''
            if name in ('release_batch.py', 'import_standings.py'):
                return real_script(this, *command)
            raise AssertionError(f'unexpected script: {command}')  # fail closed

        def process(command, **kwargs):
            if command[0] == 'node':
                self.checks.append(' '.join(command))
                return type('Done', (), {'returncode': frontend})()
            if command[0] == sys.executable and Path(command[1]).name in ('batch_import.py', 'release_batch.py', 'import_standings.py'):
                paths = [Path(part) for part in command[2:] if os.sep in str(part)]
                assert all(self.root.resolve() in path.resolve().parents for path in paths), f'a path outside the test folder: {command}'
                return real_process(command, **kwargs)
            raise AssertionError(f'unexpected command: {command}')  # fail closed: no git, no gh, nothing else

        def git(*command):
            self.git_calls.append(command)
            return {('remote', 'get-url', 'origin'): refresh.REMOTE}.get(command, '')
        args = argparse.Namespace(**{'as_of': cycle.as_of, 'offline': True, 'recheck_sheets': False, 'no_rankings': True, 'no_standings': False,
                                     'no_stage': True, 'always': False, 'retries': 0, 'retry_wait': 0, **options})
        with patch.object(refresh.Cycle, 'run', script), patch.object(refresh, 'Cycle', lambda as_of: cycle), \
                patch.object(refresh.subprocess, 'run', process), patch.object(refresh, 'git', git), \
                patch.object(refresh, 'stage', lambda cycle, summary: staged_as), patch.object(refresh, 'say', self.said.append):
            return refresh.run(args)

    def test_a_run_with_new_results_promotes_them_checks_the_site_and_commits_nothing_when_told_not_to(self):
        self.first_cycle()
        result = self.run_command(self.second_cycle())
        self.assertEqual((result['result'], result['as_of'], result['news']),
                         ('not_staged', '2026-11-27', ['1 new singles', '1 new team fixtures', 'standings of 1 league(s)']))
        self.assertEqual(sorted(rows(self.published, 'fixtures')), ['ttscore-game-101', 'ttscore-game-102', 'ttscore-game-201'])
        self.assertEqual(self.checks, ['check_reproducible_build.py', '-m unittest', 'node tests/smoke.js'],
                         'the promoted inputs are rebuilt and tested before anything could be staged')
        self.assertEqual(self.git_calls, [], '--no-stage neither reads nor writes Git')
        self.assertIn('Done. Nothing was committed (--no-stage).', self.said)
        self.assertIn('ttscore-standing-77-1', rows(self.published/'standings', 'standings'))

    def test_a_run_stopped_by_a_failing_check_is_resumed_then_staged_once(self):
        self.first_cycle()
        cycle = self.second_cycle()
        with self.assertRaisesRegex(DataError, 'The frontend checks failed; see .*refresh.log'):
            self.run_command(cycle, frontend=1, no_stage=False, no_standings=True)
        self.assertNotIn('staged', json.loads(cycle.note.read_text()), 'a run that failed its checks is not staged')
        result = self.run_command(cycle, no_stage=False, no_standings=True)
        self.assertIn(f'Resuming the refresh through 2026-11-27 in {refresh.shown(cycle.folder)}', self.said)
        self.assertEqual((result['result'], result['commit'], result['counts']['fixtures']), ('staged', 'abc1234def', 3))
        self.assertEqual(self.git_calls[:2], [('remote', 'get-url', 'origin'), ('fetch', 'origin', 'develop')], 'the checkout is checked first')
        self.assertEqual(json.loads(cycle.note.read_text())['staged'], 'abc1234def')
        self.assertFalse(cycle.staged.exists(), 'the working copies of a finished cycle are dropped')
        self.assertIn('Done. Staged on develop as abc1234. Publishing is a separate release: python3 scripts/release.py', self.said)
        again = self.run_command(cycle, no_stage=False)
        self.assertEqual((again, self.checks), ({'result': 'already_staged', 'as_of': '2026-11-27'}, []))

    def test_a_run_whose_archive_would_lose_what_a_release_published_stages_nothing(self):
        self.first_cycle()
        cycle = self.second_cycle()
        for lost, told in ((['matches: m1 was removed'], 'matches: m1 was removed; nothing was staged'),
                           (['matches: m1 was removed', 'clubs: c1 was removed'], r'matches: m1 was removed \(and 1 more\); nothing was staged')):
            with patch.object(refresh, 'no_loss', lambda cycle: lost), \
                    self.assertRaisesRegex(DataError, 'would lose or change what a release published: '+told):
                self.run_command(cycle, no_stage=False, no_standings=True)
            self.assertNotIn('staged', json.loads(cycle.note.read_text()))
        self.assertEqual(self.run_command(cycle, no_stage=False, no_standings=True)['result'], 'staged', 'only the loss held it back')

    def test_what_the_ranking_step_could_not_take_over_is_handed_on_and_never_holds_results_back(self):
        self.first_cycle()
        cycle = self.second_cycle()
        left_out = [{'category': 'Men', 'date': '2026-11-25', 'reason': 'Malformed ranking row; snapshot rejected'}]
        outcome = {'snapshots_added': 0, 'rejected': 1, 'rejected_snapshots': left_out, 'unknown_clubs': {'New Club': 2},
                   'updated': [{'category': 'Women', 'date': '2026-10-30', 'final': False, 'added': 3, 'removed': 0, 'changed': 9}]}
        steps = []

        def rankings(cycle, offline, check=False):
            steps.append('check' if check else 'import')
            return outcome
        with patch.object(refresh, 'refresh_rankings', rankings):
            result = self.run_command(cycle, no_rankings=False)
            self.assertEqual(result['result'], 'not_staged')
            self.assertIn('1 official ranking list(s) updated at the source', result['news'])
            self.assertEqual(result['issues'], [
                {'key': 'ranking:Men:2026-11-25', 'level': 'once', 'text': 'Ranking list not taken over: Men 2026-11-25 (Malformed ranking row; snapshot rejected).'},
                {'key': 'club:New Club', 'level': 'info', 'text': 'Ranking rows left without a club, because the archive does not know the club New Club (2 row(s)).'}])
            self.assertIn('  Rankings: 0 new list(s), 1 held list(s) updated from the source, 1 REJECTED; '
                          'club(s) the archive does not know: New Club', self.said)
            # The refresh itself goes on: the rest is checked and staged, and the result still names the list.
            result = self.run_command(cycle, no_rankings=False, no_stage=False)
            self.assertEqual((result['result'], result['commit'], len(result['issues'])), ('staged', 'abc1234def', 2))
        self.assertEqual(steps, ['check', 'import', 'check', 'import'])
        self.assertEqual(self.checks, ['check_reproducible_build.py', '-m unittest', 'node tests/smoke.js'])

    def test_a_ranking_step_that_fails_is_reported_and_the_results_are_still_staged(self):
        self.first_cycle()
        cycle = self.second_cycle()

        def unreadable(cycle, offline, check=False):
            raise DataError('import_rankings.py failed: Network retrieval failed: /customer_ranking.php')
        with patch.object(refresh, 'refresh_rankings', unreadable):
            result = self.run_command(cycle, no_rankings=False, no_stage=False)
        self.assertEqual((result['result'], result['news']), ('staged', ['1 new singles', '1 new team fixtures', 'standings of 1 league(s)']))
        self.assertEqual(result['issues'], [{'key': 'step:rankings', 'level': 'act', 'text': 'The official rankings could not be checked: '
                                             'import_rankings.py failed: Network retrieval failed: /customer_ranking.php'}])
        later = self.second_cycle(fixtures=(('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-1'), ('104', '26-11-28', '1-0')), as_of='2026-12-04')
        Source(later.cache, '2026-12-04T07:00:00+00:00').put('/admin/ajax/team_games.php?game=104&customer=24', sheet('104', '1004', True))

        def fails_on_import(cycle, offline, check=False):
            if check:
                return {'snapshots_added': 1, 'rejected': 0, 'rejected_snapshots': [], 'updated': []}
            raise DataError('import_rankings.py failed: disk full')
        with patch.object(refresh, 'refresh_rankings', fails_on_import):
            result = self.run_command(later, no_rankings=False, no_stage=False)
        self.assertEqual((result['result'], [item['text'] for item in result['issues']]),
                         ('staged', ['The official rankings were left as they are: import_rankings.py failed: disk full']))

    def test_an_unusual_cycle_stops_the_run_and_a_person_can_let_it_through(self):
        self.first_cycle()
        cycle = self.second_cycle()
        published = {p.name: p.read_bytes() for p in self.published.iterdir() if p.is_file()}
        with patch.object(refresh, 'MAX_NEW_RESULTS', 1), \
                self.assertRaisesRegex(DataError, r'looks like a fault at the source, not news: 2 new results in one cycle\. Nothing was written'):
            self.run_command(cycle, no_stage=False)
        self.assertEqual({p.name: p.read_bytes() for p in self.published.iterdir() if p.is_file()}, published)
        self.assertEqual(self.checks, [], 'nothing was promoted, rebuilt or tested')
        with patch.object(refresh, 'MAX_NEW_RESULTS', 1):
            result = self.run_command(cycle, no_stage=False, allow_large_change=True)
        self.assertEqual(result['result'], 'staged')

    def test_a_run_without_the_ranking_step_has_nothing_for_a_person_to_look_at(self):
        self.first_cycle()
        result = self.run_command(self.second_cycle(), no_stage=False, staged_as=None)
        self.assertEqual((result['result'], result['commit'], result['issues']), ('unchanged', None, []))

    def test_a_run_that_finds_nothing_new_writes_nothing_and_checks_nothing(self):
        played = (('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-0'))
        self.first_cycle(played)
        published = {p.name: p.read_bytes() for p in self.published.iterdir() if p.is_file()}
        cycle = self.cycle('2026-11-27')
        Source(cycle.cache, '2026-11-27T07:00:00+00:00').league('1', '77', list(played), self.TABLE, {}, detail=False)
        result = self.run_command(cycle)
        self.assertEqual((result['result'], self.checks), ('nothing_new', []))
        self.assertEqual({p.name: p.read_bytes() for p in self.published.iterdir() if p.is_file()}, published)
        self.assertFalse(cycle.folder.exists())
        self.assertIn('Nothing new at the source through 2026-11-27. Nothing was written; the archive stays as published.', self.said)

    def project(self):
        """The first cycle's published archive laid out as a checkout: imports/, data/import-plan.json and the capture folders."""
        self.first_cycle()
        shutil.copytree(self.published, self.root/'imports')
        (self.root/'data').mkdir()
        shutil.copyfile(self.root/'plan.json', self.root/'data'/'import-plan.json')
        (self.root/'no-first-cache').mkdir()
        return (patch.object(refresh, 'ROOT', self.root), patch.object(refresh, 'CAPTURE', self.root/'capture'),
                patch.object(refresh, 'CYCLES', self.root/'cycles'), patch.object(refresh, 'FIRST_CACHE', self.root/'no-first-cache'))

    def test_status_says_what_a_refresh_would_look_at_without_asking_the_source(self):
        said = []
        with contextlib.ExitStack() as stack:
            for stand_in in (*self.project(), patch.object(refresh, 'say', said.append),
                             patch.object(refresh, 'Client', lambda *a, **k: self.fail('status must not open the source'))):
                stack.enter_context(stand_in)
            refresh.status('2026-11-27')
            later = list(said)
            said.clear()
            refresh.status('2026-11-20')
        self.assertEqual(later[:2], ['The archive is checked through 2026-11-20.',
                                     'A refresh through 2026-11-27 would look at (before reading the public listing again):'])
        self.assertIn('  1 competition(s) checked before and still open at that time', later[2])
        self.assertEqual(later[3], 'Cycles on disk: 2026-11-20')
        self.assertIn('The cutoff 2026-11-20 is not later than that, so a refresh has nothing new to ask for yet. Still open:', said)

    def test_a_rehearsal_replays_the_newest_cached_responses_and_leaves_nothing_behind(self):
        said = []
        with contextlib.ExitStack() as stack:
            for stand_in in (*self.project(), patch.object(refresh, 'say', said.append)):
                stack.enter_context(stand_in)
            imports = {p.name: p.read_bytes() for p in (self.root/'imports').iterdir() if p.is_file()}
            refresh.rehearse(argparse.Namespace())
            self.assertEqual(said[-1], 'Rehearsal passed: all seven tables are byte for byte the published ones.')
            self.assertFalse((self.root/'capture'/'refresh-rehearsal').exists())
            self.assertEqual({p.name: p.read_bytes() for p in (self.root/'imports').iterdir() if p.is_file()}, imports, 'the archive is untouched')
            # An archive that does not match what the cached responses give is reported, and its rehearsal is kept for comparison.
            with (self.root/'imports'/'clubs.csv').open('a', encoding='utf-8') as clubs:
                clubs.write('club-added-by-hand,Club X\n')
            with self.assertRaises(DataError):
                refresh.rehearse(argparse.Namespace())


class NoLossTests(unittest.TestCase):
    """refresh.no_loss(): the promoted inputs, not committed yet, against the last release. The rules are test_check_no_loss's."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archive = test_check_no_loss.Archive(Path(tmp.name))  # its HEAD is the release, as after a weekly publish

    def lost(self, destination='imports'):
        with patch.object(refresh, 'ROOT', self.archive.root):
            return refresh.no_loss(SimpleNamespace(destination=self.archive.root/destination))

    def lose(self):
        self.archive.tables['matches'][0]['score2'] = '2'
        self.archive.tables['fixtures'] = []
        self.archive.write()

    def test_new_results_lose_nothing(self):
        self.archive.tables['matches'].append({**self.archive.tables['matches'][0], 'id': 'm3', 'date': '2026-11-28'})
        self.archive.write()
        self.assertEqual(self.lost(), [])

    def test_a_changed_and_a_missing_result_are_both_named_before_anything_is_committed(self):
        self.lose()
        self.assertEqual(self.lost(), ['matches: m1 changed (score2)', 'fixtures: f1 was removed'])

    def test_the_newest_release_is_the_one_compared_with(self):
        before = list(self.archive.tables['matches'])
        self.archive.tables['matches'].append({**before[0], 'id': 'm3', 'date': '2026-11-28'})
        self.archive.write()
        self.archive.commit('Release 1.0.1', tag='v1.0.1')
        self.archive.tables['matches'] = before
        self.archive.write()
        self.assertEqual(self.lost(), ['matches: m3 was removed'], 'm3 is public since 1.0.1 only')

    def test_a_cycle_that_promotes_elsewhere_is_left_to_its_own_audit(self):
        self.lose()
        self.assertEqual(self.lost(destination='rehearsal'), [])

    def test_a_checkout_without_release_tags_is_left_to_ci(self):
        self.lose()
        subprocess.run(['git', 'tag', '-d', 'v1.0.0'], cwd=self.archive.root, check=True, capture_output=True)
        self.assertEqual(self.lost(), [])


class StagingTests(unittest.TestCase):
    """The refreshed inputs go to develop as one commit; nothing else may ride along."""
    clean = {('remote', 'get-url', 'origin'): refresh.REMOTE, ('rev-parse', 'HEAD'): 'aaa', ('rev-parse', 'origin/develop'): 'aaa'}

    def git(self, answers, calls=None):
        def fake(*args):
            if calls is not None:
                calls.append(args)
            return answers.get(args, '')
        return patch.object(refresh, 'git', fake)

    def test_only_the_refreshed_inputs_may_change(self):
        self.assertEqual(refresh.unexpected(['README.md', 'data/import-plan.json', 'imports/matches.csv', 'imports/provenance.json',
                                             'imports/standings/standings.csv', 'imports/ranking-history/rankings-2026.csv']), [])
        self.assertEqual(refresh.unexpected(['imports/matches.csv', 'src/app.js', 'scripts/refresh.py', 'VERSION', 'imports/notes.txt']),
                         ['VERSION', 'imports/notes.txt', 'scripts/refresh.py', 'src/app.js'])

    def test_changed_paths_reads_real_git_status(self):
        """The first porcelain line of an unstaged change starts with a space that must survive."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            quiet = ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid']
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            for name in ('README.md', 'data/import-plan.json'):
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                (root/name).write_text('before\n')
            subprocess.run(['git', *quiet, 'add', '.'], cwd=root, check=True)
            subprocess.run(['git', *quiet, 'commit', '-q', '-m', 'start'], cwd=root, check=True)
            for name in ('README.md', 'data/import-plan.json'):
                (root/name).write_text('after\n')
            (root/'notes.txt').write_text('new\n')
            with patch.object(refresh, 'ROOT', root):
                self.assertEqual(sorted(refresh.changed_paths()), ['README.md', 'data/import-plan.json', 'notes.txt'])

    def test_a_refresh_starts_at_the_staging_branch_with_a_clean_tree(self):
        with self.git(self.clean):
            refresh.check_checkout(resuming=False)
        with self.git({**self.clean, ('rev-parse', 'origin/develop'): 'bbb'}), self.assertRaisesRegex(DataError, 'checkout at origin/develop'):
            refresh.check_checkout(resuming=False)
        porcelain = ('status', '--porcelain', '--untracked-files=all')
        with self.git({**self.clean, porcelain: ' M imports/matches.csv'}), self.assertRaisesRegex(DataError, 'other changes, first imports/matches.csv'):
            refresh.check_checkout(resuming=False)
        with self.git({**self.clean, porcelain: ' M imports/matches.csv\n M README.md'}):
            refresh.check_checkout(resuming=True)  # a resumed cycle has already promoted its inputs
        with self.git({**self.clean, porcelain: ' M imports/matches.csv\n?? notes.txt'}), self.assertRaisesRegex(DataError, 'first notes.txt'):
            refresh.check_checkout(resuming=True)
        with self.git({**self.clean, ('remote', 'get-url', 'origin'): 'https://example.invalid/x.git'}), self.assertRaisesRegex(DataError, 'Remote changed'):
            refresh.check_checkout(resuming=False)

    def test_the_commit_is_pushed_to_develop_and_validated(self):
        porcelain = ('status', '--porcelain', '--untracked-files=all')
        summary = {'counts': {'matches': 90000}, 'checked': 21}
        cycle = refresh.Cycle('2026-11-27')
        calls = []
        listing = type('Done', (), {'returncode': 0, 'stdout': json.dumps([{'name': 'Validate archive', 'status': 'completed', 'conclusion': 'success'},
                                                                           {'name': 'Something else', 'status': 'completed', 'conclusion': 'failure'}])})()
        with self.git({porcelain: ' M imports/matches.csv\n M README.md', ('rev-parse', 'HEAD'): 'abc1234'}, calls), \
                patch.object(refresh.subprocess, 'run', lambda *a, **k: listing), patch.object(refresh, 'say', lambda text: None):
            self.assertEqual(refresh.stage(cycle, summary), 'abc1234')
        self.assertEqual(calls[1:], [('add', '--', 'imports/matches.csv', 'README.md'),
                                     ('commit', '-m', 'Refresh results through 2026-11-27: 90000 singles, 21 competitions checked'),
                                     ('push', 'origin', 'HEAD:develop'), ('rev-parse', 'HEAD')])
        failed = type('Done', (), {'returncode': 0, 'stdout': json.dumps([{'name': 'Validate archive', 'status': 'completed', 'conclusion': 'failure'}])})()
        with self.git({porcelain: ' M README.md', ('rev-parse', 'HEAD'): 'abc1234'}), patch.object(refresh.subprocess, 'run', lambda *a, **k: failed), \
                patch.object(refresh, 'say', lambda text: None), self.assertRaisesRegex(DataError, '"Validate archive" failed for abc1234'):
            refresh.stage(cycle, summary)
        calls.clear()
        with self.git({porcelain: ' M src/app.js'}, calls), self.assertRaisesRegex(DataError, 'Unexpected paths changed, first src/app.js'):
            refresh.stage(cycle, summary)
        self.assertEqual(calls, [porcelain])  # nothing was added, committed or pushed
        with self.git({}), patch.object(refresh, 'say', lambda text: None):
            self.assertIsNone(refresh.stage(cycle, summary))

    def test_staging_waits_for_the_validation_workflow_and_gives_up_after_the_time_allowed(self):
        porcelain = ('status', '--porcelain', '--untracked-files=all')
        answers = {porcelain: ' M imports/matches.csv', ('rev-parse', 'HEAD'): 'abc1234'}
        summary, cycle = {'counts': {'matches': 90000}, 'checked': 21}, refresh.Cycle('2026-11-27')
        done = lambda code, runs: type('Done', (), {'returncode': code, 'stdout': json.dumps(runs), 'stderr': 'error connecting to api.github.com' if code else ''})()
        pending = [{'name': 'Validate archive', 'status': 'in_progress', 'conclusion': ''}]
        passed = [{'name': 'Validate archive', 'status': 'completed', 'conclusion': 'success'}]
        clock, naps = [0], []

        def nap(seconds):
            naps.append(seconds)
            clock[0] += seconds
        listings = iter([done(1, []), done(0, pending), done(0, passed)])  # gh not reachable, then running, then passed
        with self.git(answers), patch.object(refresh.subprocess, 'run', lambda *a, **k: next(listings)), patch.object(refresh, 'say', lambda text: None), \
                patch.object(refresh.time, 'sleep', nap), patch.object(refresh.time, 'monotonic', lambda: clock[0]):
            self.assertEqual(refresh.stage(cycle, summary), 'abc1234')
            self.assertEqual(naps, [20, 20])
            naps.clear()
            with patch.object(refresh.subprocess, 'run', lambda *a, **k: done(0, pending)), \
                    self.assertRaisesRegex(refresh.SourceUnavailable, 'GitHub did not finish "Validate archive" for abc1234 within 2 minutes'):
                refresh.stage(cycle, summary, wait_minutes=2)  # the commit is pushed: a later run can ask GitHub again
            self.assertEqual(sum(naps), 120)

    def test_a_git_command_that_fails_stops_the_refresh_with_what_git_said(self):
        failed = type('Done', (), {'returncode': 128, 'stdout': '', 'stderr': 'fatal: not a git repository\n'})()
        with patch.object(refresh.subprocess, 'run', lambda *a, **k: failed), \
                self.assertRaisesRegex(DataError, 'git rev-parse HEAD failed: fatal: not a git repository'):
            refresh.git('rev-parse', 'HEAD')

    def test_a_git_command_that_stalls_is_given_up_and_reads_as_trouble_with_the_network(self):
        asked = []

        def stalled(command, **kwargs):
            asked.append(kwargs.get('timeout'))
            raise subprocess.TimeoutExpired(command, kwargs['timeout'])
        with patch.object(refresh.subprocess, 'run', stalled), self.assertRaises(DataError) as stopped:
            refresh.git('push', 'origin', 'HEAD:develop')
        self.assertEqual(asked, [refresh.GIT_TIMEOUT], 'every Git command has a time limit')
        self.assertEqual(str(stopped.exception), f'git push origin HEAD:develop failed: timed out after {refresh.GIT_TIMEOUT} seconds')
        import update_site
        self.assertTrue(update_site.network_trouble(stopped.exception), 'so the run waits and tries again instead of stopping for a person')

    def test_gh_that_is_broken_is_told_from_github_that_did_not_answer(self):
        def answer(code, stdout='', stderr=''):
            return lambda command, **kwargs: type('Done', (), {'returncode': code, 'stdout': stdout, 'stderr': stderr})()
        runs = [{'name': 'Validate archive', 'status': 'completed', 'conclusion': 'success', 'databaseId': 1}]
        with patch.object(refresh.subprocess, 'run', answer(0, json.dumps(runs))):
            self.assertEqual(refresh.github_runs('abc1234'), runs)
        for offline in ('error connecting to api.github.com\ncheck your internet connection', 'HTTP 502: Bad Gateway',
                        'API rate limit exceeded for user', 'dial tcp: i/o timeout'):
            with patch.object(refresh.subprocess, 'run', answer(1, '', offline)):
                self.assertIsNone(refresh.github_runs('abc1234'), offline)
        with patch.object(refresh.subprocess, 'run', answer(1, '', 'something gh never said before: EOF')):
            self.assertIsNone(refresh.github_runs('abc1234'), 'what is not known to need a person is asked again later')
        self.assertEqual(refresh.last_gh_said(), ' (gh last said: something gh never said before: EOF)', 'and told if the run gives up waiting')
        with patch.object(refresh.subprocess, 'run', answer(0, 'not json')):
            self.assertIsNone(refresh.github_runs('abc1234'))
        with patch.object(refresh.subprocess, 'run', answer(0, '[]')):
            self.assertEqual((refresh.github_runs('abc1234'), refresh.last_gh_said()), ([], ''), 'an answer clears what gh said before')

        def stalled(command, **kwargs):
            raise subprocess.TimeoutExpired(command, kwargs['timeout'])
        with patch.object(refresh.subprocess, 'run', stalled):
            self.assertIsNone(refresh.github_runs('abc1234'), 'a gh that hangs is asked again later')
        with patch.object(refresh.subprocess, 'run', answer(1, '', 'HTTP 401: Bad credentials (https://api.github.com/graphql)\n'
                                                                   'Try authenticating with:  gh auth login')), \
                self.assertRaisesRegex(DataError, r'The GitHub command line \(gh\) failed: Try authenticating with:  gh auth login\. '
                                                  r'Check "gh auth status" on the Mac'):
            refresh.github_runs('abc1234')

        def missing(command, **kwargs):
            raise FileNotFoundError(2, 'No such file or directory', 'gh')
        with patch.object(refresh.subprocess, 'run', missing), self.assertRaisesRegex(DataError, r'gh\) could not be started'):
            refresh.github_runs('abc1234')

    def test_a_project_script_that_fails_stops_the_cycle_and_names_its_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            cycle = refresh.Cycle('2026-11-27', folder=Path(tmp))
            outcome = type('Done', (), {'returncode': 0, 'stdout': 'first line\n{"checked": 3}\n', 'stderr': ''})()
            asked = []
            with patch.object(refresh.subprocess, 'run', lambda command, **k: asked.append(command) or outcome):
                self.assertEqual(cycle.run(refresh.SCRIPTS/'release_batch.py', '--promote'), 'first line\n{"checked": 3}\n')
                outcome.returncode, outcome.stdout = 1, ''
                outcome.stderr = 'Traceback (most recent call last):\n  ...\nimport_csv.DataError: Baseline matches record missing: g1\n'
                with self.assertRaisesRegex(DataError, r'release_batch.py failed: import_csv.DataError: Baseline matches record missing: g1 '
                                                       r'\(see .*refresh.log\)'):
                    cycle.run(refresh.SCRIPTS/'release_batch.py', '--promote')  # the reason is in the message, not only in the log
                outcome.stderr = ''
                with self.assertRaisesRegex(DataError, 'release_batch.py failed: no message'):
                    cycle.run(refresh.SCRIPTS/'release_batch.py', '--promote')
            self.assertEqual(asked[0], [sys.executable, str(refresh.SCRIPTS/'release_batch.py'), '--promote'])
            self.assertIn('--promote\nfirst line', cycle.log.read_text(), 'the command and what it printed are in the cycle log')
            self.assertIn('Baseline matches record missing: g1', cycle.log.read_text())

    def test_the_ranking_step_asks_for_every_held_category_since_the_latest_list_and_reports_what_happened(self):
        with tempfile.TemporaryDirectory() as tmp:
            cycle = refresh.Cycle('2026-11-27', folder=Path(tmp)/'cycle', destination=Path(tmp)/'published')
            history = cycle.destination/'ranking-history'
            history.mkdir(parents=True)
            form = lambda category: {'request': {'form': {'agecategoryid': category, 'select-date': '0'}}}
            (history/'provenance.json').write_text(json.dumps({
                'requests': {'a': form('15'), 'b': form('9'), 'c': {'request': {'form': None}}},
                'coverage': {'rankings': [{'category': 'Men', 'date': '2026-10-01'}, {'category': 'Men', 'date': '2026-10-30'}]}}))
            asked, outcome = [], {'snapshots_added': 2, 'rejected': 0, 'rejected_snapshots': []}
            left_out = [{'category': 'Men', 'date': '2026-11-25', 'reason': 'Malformed ranking row; snapshot rejected'}]
            with patch.object(refresh.Cycle, 'run', lambda this, *command: asked.append([str(part) for part in command]) or 'progress\n'+json.dumps(outcome)):
                self.assertEqual(refresh.refresh_rankings(cycle), outcome)
                self.assertEqual(refresh.ranking_text(outcome), '2 new list(s)')
                outcome.update(rejected=1, rejected_snapshots=left_out, updated=[{}, {}, {}], unknown_clubs={'New Club': 4})
                handed_on = refresh.refresh_rankings(cycle, offline=True, check=True)
                self.assertEqual(handed_on['rejected_snapshots'], left_out, 'the lists left out are handed on, so an unattended run can report them')
                self.assertEqual(refresh.ranking_text(handed_on), '2 new list(s), 3 held list(s) updated from the source, 1 REJECTED; '
                                                                  'club(s) the archive does not know: New Club')
            # Every category the history holds, from its newest list on, following the source's live latest list.
            self.assertEqual(asked[0][-7:], ['--since', '2026-10-30', '--follow-latest', '--category', '9', '--category', '15'])
            self.assertEqual((asked[0][0], asked[1][-2:]), (str(refresh.SCRIPTS/'import_rankings.py'), ['--check', '--offline']))

    def test_a_worktree_uses_the_capture_folder_of_its_main_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, tree = Path(tmp).resolve()/'main', Path(tmp).resolve()/'tree'
            quiet = ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid']
            main.mkdir()
            subprocess.run(['git', 'init', '-q'], cwd=main, check=True)
            (main/'README.md').write_text('x\n')
            subprocess.run(['git', *quiet, 'add', '.'], cwd=main, check=True)
            subprocess.run(['git', *quiet, 'commit', '-q', '-m', 'start'], cwd=main, check=True)
            subprocess.run(['git', 'worktree', 'add', '-q', str(tree)], cwd=main, check=True)
            with patch.object(refresh, 'ROOT', tree), patch.dict(os.environ, {}, clear=False):
                os.environ.pop('GREEK_TT_CAPTURE', None)
                self.assertEqual(refresh.capture_root(), tree/'capture')  # no shared folder yet: its own
                (main/'capture').mkdir()
                self.assertEqual(refresh.capture_root(), main/'capture')
                (tree/'capture').mkdir()
                self.assertEqual(refresh.capture_root(), tree/'capture')  # its own folder wins when it has one
                os.environ['GREEK_TT_CAPTURE'] = str(main/'elsewhere')
                self.assertEqual(refresh.capture_root(), main/'elsewhere')

    def test_messages_can_name_a_capture_folder_outside_the_checkout(self):
        with patch.object(refresh, 'ROOT', Path('/repo/worktree')):
            self.assertEqual(refresh.shown(Path('/repo/worktree/capture/refresh/2026-12-01')), Path('capture/refresh/2026-12-01'))
            self.assertEqual(refresh.shown(Path('/repo/capture/refresh/2026-12-01')), Path('/repo/capture/refresh/2026-12-01'))

    def test_a_resumed_cycle_starts_from_the_inputs_as_committed_and_keeps_a_reviewed_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            quiet = ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid']
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            files = {'README.md': 'coverage\n', 'imports/matches.csv': 'id\n1\n', 'imports/ranking-history/provenance.json': '{}\n',
                     'data/import-plan.json': '{"plan": 1}\n'}
            for name, text in files.items():
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                (root/name).write_text(text)
            subprocess.run(['git', *quiet, 'add', '.'], cwd=root, check=True)
            subprocess.run(['git', *quiet, 'commit', '-q', '-m', 'start'], cwd=root, check=True)
            # What a cycle that was cut short can leave: half of a promotion, a temporary file, an edited plan.
            (root/'README.md').write_text('half written\n')
            (root/'imports/matches.csv').write_text('id\n1\n2\n')
            (root/'imports/ranking-history/provenance.json').write_text('{"new": true}\n')
            (root/'imports/ranking-history/rankings-2026.csv.tmp').write_text('partial')
            (root/'data/import-plan.json').write_text('{"plan": 2, "accepted_source_changes": ["g1"]}\n')
            with patch.object(refresh, 'ROOT', root):
                refresh.restore_inputs()
                self.assertEqual(refresh.changed_paths(), ['data/import-plan.json'])
            self.assertEqual(((root/'README.md').read_text(), (root/'imports/matches.csv').read_text()), ('coverage\n', 'id\n1\n'))
            self.assertIn('accepted_source_changes', (root/'data/import-plan.json').read_text())

    def test_the_refresh_is_outside_the_adapter_fingerprint(self):
        source = (Path(refresh.__file__).parent/'batch_import.py').read_text()
        self.assertNotIn('refresh.py', source.split('def adapter_hash')[1].split('def ')[0])


class CommandLineTests(unittest.TestCase):
    """main(): which step each command starts. The steps themselves are stand-ins, so nothing is fetched or written."""

    def main(self, *arguments, fails=None):
        started = []

        def step(name):
            def recorded(value):
                started.append((name, value))
                if fails:
                    raise fails
            return recorded
        with patch.object(refresh, 'run', step('run')), patch.object(refresh, 'rehearse', step('rehearse')), patch.object(refresh, 'status', step('status')), \
                patch.object(refresh, 'git', lambda *a: self.fail('main() itself must not reach Git')), patch.object(sys, 'argv', ['refresh.py', *arguments]):
            refresh.main()
        return started

    def test_without_a_command_it_only_reports_and_the_cutoff_defaults_to_yesterday_in_athens(self):
        (name, as_of), = self.main()
        self.assertEqual((name, as_of), ('status', refresh.yesterday()))
        self.assertLess(dt.date.fromisoformat(as_of), dt.datetime.now(dt.timezone.utc).date()+dt.timedelta(days=1))
        self.assertEqual(self.main('--as-of', '2026-11-27'), [('status', '2026-11-27')])

    def test_run_and_rehearse_receive_the_options_given(self):
        (name, args), = self.main('run', '--as-of', '2026-11-27', '--recheck-sheets', '--no-stage', '--retries', '5')
        self.assertEqual((name, args.as_of, args.recheck_sheets, args.no_stage, args.offline, args.always, args.retries, args.retry_wait),
                         ('run', '2026-11-27', True, True, False, False, 5, 10))
        self.assertEqual(self.main('rehearse')[0][0], 'rehearse')

    def test_a_cutoff_that_is_not_a_date_is_refused_before_anything_starts(self):
        with patch.object(sys, 'stderr', io.StringIO()) as said, self.assertRaises(SystemExit) as refused:
            self.main('run', '--as-of', 'last friday')
        self.assertEqual(refused.exception.code, 2)
        self.assertIn('--as-of must be a date, YYYY-MM-DD', said.getvalue())

    def test_a_stop_in_any_step_ends_the_command_with_the_reason(self):
        with self.assertRaises(SystemExit) as stopped:
            self.main('run', fails=DataError('Event 874: 1 published record(s) changed'))
        self.assertEqual(str(stopped.exception), 'Refresh stopped: Event 874: 1 published record(s) changed')

    def test_progress_is_printed_as_it_happens(self):
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            refresh.say('Starting the refresh through 2026-11-27')
        self.assertEqual(printed.getvalue(), 'Starting the refresh through 2026-11-27\n')
        self.assertEqual(refresh.number('ttscore-874'), 874)
        self.assertRegex(refresh.now_utc(), r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$')


class CoverageWordingTests(unittest.TestCase):
    def test_identity_corrections_are_counted_from_the_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'identity-corrections.json'
            self.assertEqual(corrections_line(path), '')
            path.write_text(json.dumps({'players': [{}, {}], 'clubs': [{}]}))
            self.assertIn('**3 reviewed identity corrections**', corrections_line(path))
            self.assertIn('2 athletes', corrections_line(path))
            path.write_text(json.dumps({'players': [], 'clubs': []}))
            self.assertEqual(corrections_line(path), '')

    def test_a_refresh_is_described_as_one(self):
        batch = {'attempted': 19, 'eligible': 21, 'pending': 2, 'deferred': [{}], 'as_of': '2026-11-27'}
        data = {kind: [] for kind in TYPES}
        data['meta'] = {'legacy_events_not_in_current_catalog': [],
                        'provenance': {'coverage': {'batch': batch, 'event_catalog': {'count': 520}, 'issues': [], 'rankings': []}}}
        archive = coverage_section(data, dt.date(2026, 11, 28))
        self.assertIn('The current resumable batch has checked **19 of 21 additional eligible competitions**', archive)
        self.assertIn('- **520 publicly listed TTScore events**.\n- **0 additional', archive)
        self.assertIn('from 0 competitions across the listed seasons.', archive)
        batch.update(kind='refresh', rechecked=17)
        text = coverage_section(data, dt.date(2026, 11, 28))
        self.assertIn('The latest refresh checked **19 of 21 competitions** that were still in progress, finished lately or newly listed, '
                      '17 of them already in the archive. **2 remain queued**, and 1 listings remain explicitly deferred', text)
        self.assertIn('dated on or before 27 November 2026', text)
        self.assertNotIn('resumable batch', text)

    def test_the_seasons_are_the_ones_the_source_lists(self):
        batch = {'attempted': 1, 'eligible': 1, 'pending': 0, 'deferred': [], 'as_of': '2026-11-27', 'kind': 'refresh'}
        coverage = {'batch': batch, 'issues': [], 'rankings': [], 'event_catalog': {'count': 521, 'seasons': ['2019-20', '2018-19']}}
        data = {kind: [] for kind in TYPES}
        data['meta'] = {'legacy_events_not_in_current_catalog': [], 'provenance': {'coverage': coverage}}
        text = coverage_section(data, dt.date(2026, 11, 28))
        self.assertIn('events**, reconciled across 2018–19 through 2019–20.\n- **0 additional', text)
        self.assertIn('across all two listed seasons.', text)
        coverage['earlier_accounts'] = {'count': 36, 'seasons': ['2017-18', '2016-17']}
        text = coverage_section(data, dt.date(2026, 11, 28))
        self.assertIn("- **36 more events** from the public listings of the federation's earlier TTScore accounts, 2016–17 through 2017–18.\n", text)
        self.assertIn('across all four listed seasons.', text)
        coverage['earlier_accounts'] = {'count': 1, 'seasons': ['2017-18']}
        self.assertIn('accounts, 2017–18.\n', coverage_section(data, dt.date(2026, 11, 28)))


if __name__ == '__main__':
    unittest.main()
