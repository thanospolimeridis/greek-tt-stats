import contextlib
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import import_standings  # noqa: E402
import standings  # noqa: E402
from build import build_site  # noqa: E402
from import_csv import DataError  # noqa: E402
from import_standings import collect  # noqa: E402
from ttscore import BASE, SourceAccessError, digest  # noqa: E402

URL = 'https://app.ttscore.io/tournament_groups_league.php?event=7&customer=24'
CLUB_A = 'club-name-'+hashlib.sha256('Club A'.encode()).hexdigest()[:16]


def table(group, lines, headers=standings.HEADERS):
    """Synthetic overview markup shaped like the source's league group table."""
    head = ''.join(f'<th width="5%">{h}</th>' for h in headers)
    body = ''.join(f'<tr class="pos-{c[0]}"><td class="">{c[0]}</td><td class="player">{c[1]}</td><td class="wins">{c[2]}</td>'
                   f'<td class="lost">{c[3]}</td><td class="disq">{c[4]}</td><td class="pts">{c[5]}</td></tr>' for c in lines)
    return (f'<div class="groups" id="grp-1" data-id="{group}"><table id="grpstatus-1"><caption> League '
            f"<button onclick=\"loadSchedule('{group}', '1')\">Results</button></caption>"
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def standing(group, slot, points, club='Club A', team=None, club_id=CLUB_A, event='ttscore-7', source='s1', **extra):
    return {'id': f'ttscore-standing-{group}-{slot}', 'event_id': event, 'group_id': group, 'category': 'Men', 'slot': slot,
            'club_name': club, 'team_name': team or club, 'club_id': club_id, 'wins': 1, 'losses': 0, 'disqualified': 0,
            'points': points, 'as_of': '2026-11-20', 'source_id': source, 'source_url': URL, **extra}


def catalog():
    return {'events': [{'id': 'ttscore-7'}, {'id': 'ttscore-8'}], 'clubs': [{'id': CLUB_A, 'name': 'Club A'}],
            'players': [], 'rankings': [], 'matches': [], 'doubles': [], 'fixtures': [], 'meta': {}}


def write_folder(folder, rows, requests=('s1',), coverage=None):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/'standings.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=standings.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    if coverage is None:
        counts = {}
        for r in rows:
            key = (r['event_id'].removeprefix('ttscore-'), r['group_id'])
            counts[key] = counts.get(key, 0)+1
        coverage = [{'event': e, 'group': g, 'rows': n} for (e, g), n in sorted(counts.items())]
    manifest = {'adapter': 'test', 'requests': {k: {} for k in requests}, 'coverage': {'standings': coverage},
                'csv_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob('*.csv'))}}
    (folder/'provenance.json').write_text(json.dumps(manifest))


class ParseTests(unittest.TestCase):
    def test_rows_keep_the_source_numbers_and_split_club_from_team(self):
        body = table('55', [(1, 'Club A   - Club A', 8, 0, 0, 16), (2, 'Club B  - Club B &amp; Friends', 1, 7, 1, 8)])
        self.assertEqual(standings.parse_groups(body), [('55', [
            {'slot': 1, 'club_name': 'Club A', 'team_name': 'Club A', 'wins': 8, 'losses': 0, 'disqualified': 0, 'points': 16},
            {'slot': 2, 'club_name': 'Club B', 'team_name': 'Club B & Friends', 'wins': 1, 'losses': 7, 'disqualified': 1, 'points': 8}], 0)])

    def test_points_are_never_recomputed(self):
        # The source is not consistent about whether Disq is inside Lost; its Pts stand as published.
        rows = standings.parse_groups(table('55', [(1, 'Club A - Club A', 0, 0, 2, 0), (2, 'Club B - Club B', 1, 2, 1, 3)]))[0][1]
        self.assertEqual([r['points'] for r in rows], [0, 3])

    def test_empty_draw_slots_are_counted_not_listed(self):
        group, rows, placeholders = standings.parse_groups(table('55', [(1, 'Χ  - X - BYE', 0, 0, 0, 0), (2, 'Club A - Club A', 1, 0, 0, 2)]))[0]
        self.assertEqual(([r['club_name'] for r in rows], placeholders), (['Club A'], 1))

    def test_several_groups_in_one_response(self):
        body = table('55', [(1, 'Club A - Club A', 1, 0, 0, 2)])+table('56', [(1, 'Club B - Club B', 0, 1, 0, 1)])
        self.assertEqual([g for g, _, _ in standings.parse_groups(body)], ['55', '56'])
        self.assertEqual(standings.parse_groups('<p>No groups</p>'), [])

    def test_unexpected_markup_is_rejected(self):
        for message, body in (
                ('columns changed', table('55', [(1, 'Club A - Club A', 1, 0, 0, 2)], headers=['#', 'Participant', 'Wins', 'Lost', 'Pts'])),
                ('unexpected team label', table('55', [(1, 'Person A. - ', 3, 0, 0, 6)])),
                ('unexpected team label', table('55', [(1, 'Club - A - B', 3, 0, 0, 6)])),
                ('unreadable standings row', table('55', [(1, 'Club A - Club A', 'x', 0, 0, 6)])),
                ('repeated draw slot', table('55', [(1, 'Club A - Club A', 1, 0, 0, 2), (1, 'Club B - Club B', 0, 1, 0, 1)]))):
            with self.assertRaisesRegex(DataError, message):
                standings.parse_groups(body)


class Client:
    """Stands in for ttscore.Client: canned bodies keyed like the real requests."""
    def __init__(self, pages):
        self.pages, self.records = pages, {}

    def get(self, path, form=None):
        key = path if form is None else f"{form['event']}:{form['agecategoryid_league']}"
        self.records[key] = {'retrieved_at': '2026-11-20T23:41:33+00:00'}
        return self.pages[key], key


class CollectTests(unittest.TestCase):
    def test_collect_links_known_clubs_and_reports_unreadable_groups(self):
        selector = '<select name="agecategoryid_league"><option value="281">Men</option><option value="282">Women</option></select>'
        client = Client({'/tournament_groups_league.php?event=7&customer=24': selector,
                         '7:281': table('55', [(1, 'Club A - Club A', 2, 0, 0, 4), (2, 'Club Z - Club Z', 0, 2, 0, 2)]),
                         '7:282': table('56', [(1, 'Person A. - ', 1, 0, 0, 2)])})
        rows, coverage, rejected = collect(client, ['7'], {CLUB_A})
        self.assertEqual([(r['id'], r['club_id'], r['category'], r['as_of'], r['source_id']) for r in rows],
                         [('ttscore-standing-55-1', CLUB_A, 'Men', '2026-11-20', '7:281'), ('ttscore-standing-55-2', '', 'Men', '2026-11-20', '7:281')])
        self.assertEqual(rows[0]['source_url'], URL)
        self.assertEqual(coverage, [{'event': '7', 'group': '55', 'category': 'Men', 'rows': 2, 'placeholders_skipped': 0,
                                     'as_of': '2026-11-20', 'source_id': '7:281'}])
        self.assertEqual([(r['category'], r['source_id']) for r in rejected], [('Women', '7:282')])
        self.assertIn('unexpected team label', rejected[0]['reason'])


class LoadTests(unittest.TestCase):
    def load(self, rows, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'standings'
            write_folder(folder, rows, **kwargs)
            return standings.load(folder, catalog())

    def assertRejects(self, message, rows, **kwargs):
        with self.assertRaisesRegex(DataError, message):
            self.load(rows, **kwargs)

    def test_missing_folder_means_no_standings(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(standings.load(Path(tmp)/'absent', catalog()))

    def test_valid_table_merges_in_a_fixed_order_with_a_summary(self):
        rows = [standing('60', 1, 2, event='ttscore-8'), standing('55', 2, 4), standing('55', 1, 6)]
        merged = standings.merge(catalog(), self.load(rows))
        self.assertEqual([r['id'] for r in merged['standings']], ['ttscore-standing-55-1', 'ttscore-standing-55-2', 'ttscore-standing-60-1'])
        self.assertEqual((merged['standings'][0]['points'], merged['standings'][0]['slot']), (6, 1))
        summary = merged['meta']['league_standings']
        self.assertEqual((summary['rows'], summary['groups'], summary['events']), (3, 2, 2))
        self.assertEqual([i['path'] for i in merged['meta']['inputs']], ['imports/standings/standings.csv', 'imports/standings/provenance.json'])
        again = standings.merge(catalog(), self.load(rows))
        self.assertEqual(json.dumps(merged, sort_keys=True), json.dumps(again, sort_keys=True))

    def test_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'standings'
            write_folder(folder, [standing('55', 1, 6)])
            with (folder/'standings.csv').open('a', encoding='utf-8') as f:
                f.write('\n')
            with self.assertRaisesRegex(DataError, 'hash does not match'):
                standings.load(folder, catalog())

    def test_rows_must_belong_to_the_catalog_and_the_manifest(self):
        self.assertRejects('unknown event', [standing('55', 1, 6, event='ttscore-99')])
        self.assertRejects('unknown club', [standing('55', 1, 6, club_id='club-name-missing')])
        self.assertRejects('unknown provenance', [standing('55', 1, 6, source='zz')])
        self.assertRejects('unexpected source URL', [standing('55', 1, 6, source_url='https://example.com/x')])
        self.assertRejects('group belongs to another event', [standing('55', 1, 6), standing('55', 2, 4, event='ttscore-8')])
        self.assertRejects('do not match the coverage', [standing('55', 1, 6)], coverage=[{'event': '7', 'group': '55', 'rows': 2}])

    def test_malformed_rows(self):
        self.assertRejects('id does not match', [standing('55', 1, 6, id='ttscore-standing-55-9')])
        self.assertRejects('duplicate row', [standing('55', 1, 6), standing('55', 1, 6)])
        self.assertRejects('points', [standing('55', 1, -1)])
        self.assertRejects('wins', [standing('55', 1, 6, wins='many')])
        self.assertRejects('invalid retrieval date', [standing('55', 1, 6, as_of='yesterday')])
        self.assertRejects('missing team or category', [standing('55', 1, 6, category='')])

    def test_unlinked_club_is_allowed(self):
        self.assertEqual(self.load([standing('55', 1, 6, club='Club Z', club_id='')])['rows'][0]['club_id'], '')

    def test_a_catalog_without_standings_is_merged_unchanged(self):
        self.assertEqual(standings.merge(catalog(), None), catalog())

    def test_a_table_with_other_columns_or_ragged_rows_is_rejected(self):
        header = ','.join(standings.COLUMNS)
        for message, text in (('standings.csv: columns do not match the standings table', header.replace(',points,', ',pts,')+'\n'),
                              ('standings.csv: inconsistent column count', header+'\n'+','.join(['x']*(len(standings.COLUMNS)+1))+'\n'),
                              ('standings.csv: inconsistent column count', header+'\nttscore-standing-55-1,ttscore-7\n')):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)/'standings'
                folder.mkdir()
                (folder/'standings.csv').write_text(text, encoding='utf-8')
                manifest = {'requests': {}, 'coverage': {'standings': []},
                            'csv_sha256': {'standings.csv': hashlib.sha256(text.encode()).hexdigest()}}
                (folder/'provenance.json').write_text(json.dumps(manifest))
                with self.assertRaisesRegex(DataError, message):
                    standings.load(folder, catalog())


def store(cache, path, body, form=None, when='2026-11-20T23:41:33+00:00'):
    """Write one response the way the collector's client caches it. Returns the request key."""
    request = {'url': BASE+path, 'method': 'POST' if form is not None else 'GET', 'form': form}
    key, data = digest(json.dumps(request, sort_keys=True).encode()), body.encode()
    cache.mkdir(parents=True, exist_ok=True)
    (cache/f'{key}.body').write_bytes(data)
    (cache/f'{key}.json').write_text(json.dumps({'request': request, 'retrieved_at': when, 'sha256': digest(data),
                                                 'bytes': len(data), 'status': 200}), encoding='utf-8')
    return key


class ImportCommandTests(unittest.TestCase):
    """main() in this process: the real catalog build and the real client, offline, over a cache in a temporary folder."""

    MEN_7 = [(1, 'Club A - Club A', 2, 0, 0, 4), (2, 'Χ - X - BYE', 0, 0, 0, 0), (3, 'Club Z - Club Z', 0, 2, 0, 2)]
    MEN_8 = [(1, 'Club A - Club A II', 1, 0, 0, 2), (2, 'Club B - Club B', 0, 1, 0, 1)]
    UNREADABLE = [(1, 'Person A. - ', 1, 0, 0, 2)]
    CATEGORIES = {'Men': '281', 'Women': '282'}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.imports, self.cache, self.output = self.root/'imports', self.root/'cache', self.root/'standings'
        self.imports.mkdir()
        for kind, rows in (('events', [{'id': f'ttscore-{n}', 'name': f'League {n}', 'season': '2026-27',
                                        'source_url': f'{BASE}/customer/24/event/{n}'} for n in ('7', '8')]),
                           ('clubs', [{'id': CLUB_A, 'name': 'Club A'}])):
            with (self.imports/f'{kind}.csv').open('w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
        manifest = {'adapter': 'test', 'requests': {}, 'coverage': {'leagues': {'7': {}, '8': {}}},
                    'csv_sha256': {p.name: digest(p.read_bytes()) for p in sorted(self.imports.glob('*.csv'))}}
        (self.imports/'provenance.json').write_text(json.dumps(manifest), encoding='utf-8')
        self.keys = {**self.league(self.cache, '7', Men=table('55', self.MEN_7), Women=table('56', self.UNREADABLE)),
                     **self.league(self.cache, '8', Men=table('60', self.MEN_8), Women=table('61', self.UNREADABLE))}

    def league(self, cache, event, when='2026-11-20T23:41:33+00:00', **overviews):
        """One league as the source showed it at one moment: robots.txt, its page and one overview per category.

        Returns the key of each overview by (event, category).
        """
        store(cache, '/robots.txt', 'User-agent: *\nAllow: /\n', when=when)
        choices = ''.join(f'<option value="{self.CATEGORIES[name]}">{name}</option>' for name in overviews)
        store(cache, f'/tournament_groups_league.php?event={event}&customer=24',
              f'<select name="agecategoryid_league">{choices}</select>', when=when)
        return {(event, name): store(cache, '/tournament_groups_league.php', body, {
            'event': event, 'customer': '24', 'getStats': '1', 'agecategoryid_league': self.CATEGORIES[name]}, when)
            for name, body in overviews.items()}

    def run_import(self, *options, cache=None):
        """The summary main() prints. Every path option points into the temporary folder and the client is offline;
        a request or a wait would fail the test instead of reaching the network."""
        argv = ['import_standings.py', '--imports', str(self.imports), '--output', str(self.output),
                '--cache', str(cache or self.cache), '--offline', *options]
        out, self.err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out), contextlib.redirect_stderr(self.err), \
                patch.object(urllib.request.OpenerDirector, 'open', side_effect=AssertionError('network request')), \
                patch('time.sleep', side_effect=AssertionError('waited')):
            import_standings.main()
        return json.loads(out.getvalue())

    def published(self):
        return standings.read_rows(self.output/'standings.csv')

    def manifest(self):
        return json.loads((self.output/'provenance.json').read_text(encoding='utf-8'))

    def cached(self):
        return sorted(p.stem for p in self.cache.glob('*.json'))

    def test_a_run_from_the_cache_writes_every_league_table_with_its_manifest(self):
        summary = self.run_import()
        self.assertEqual([(r['event'], r['category']) for r in summary.pop('rejected_tables')], [('7', 'Women'), ('8', 'Women')])
        self.assertEqual(summary, {'events': 2, 'groups': 2, 'rows': 4, 'placeholders_skipped': 1, 'rejected': 2})
        men7, men8 = self.keys['7', 'Men'], self.keys['8', 'Men']
        self.assertEqual([(r['id'], r['event_id'], r['club_name'], r['team_name'], r['club_id'], r['points'], r['as_of'], r['source_id'])
                          for r in self.published()], [
            ('ttscore-standing-55-1', 'ttscore-7', 'Club A', 'Club A', CLUB_A, '4', '2026-11-20', men7),
            ('ttscore-standing-55-3', 'ttscore-7', 'Club Z', 'Club Z', '', '2', '2026-11-20', men7),
            ('ttscore-standing-60-1', 'ttscore-8', 'Club A', 'Club A II', CLUB_A, '2', '2026-11-20', men8),
            ('ttscore-standing-60-2', 'ttscore-8', 'Club B', 'Club B', '', '1', '2026-11-20', men8)])
        manifest = self.manifest()
        self.assertEqual(manifest['adapter'], import_standings.ADAPTER)
        self.assertEqual(manifest['coverage']['standings'], [
            {'event': '7', 'group': '55', 'category': 'Men', 'rows': 2, 'placeholders_skipped': 1, 'as_of': '2026-11-20', 'source_id': men7},
            {'event': '8', 'group': '60', 'category': 'Men', 'rows': 2, 'placeholders_skipped': 0, 'as_of': '2026-11-20', 'source_id': men8}])
        rejections = manifest['coverage']['standing_rejections']
        self.assertEqual([(r['event'], r['category'], r['source_id']) for r in rejections],
                         [('7', 'Women', self.keys['7', 'Women']), ('8', 'Women', self.keys['8', 'Women'])])
        self.assertIn('Group 56: unexpected team label', rejections[0]['reason'])
        # Every response read is recorded: robots.txt, the two league pages and the four overviews.
        self.assertEqual((len(manifest['requests']), sorted(manifest['requests'])), (7, self.cached()))
        self.assertEqual(manifest['csv_sha256'], {'standings.csv': digest((self.output/'standings.csv').read_bytes())})
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ['provenance.json', 'standings.csv'])  # no temporary file is left
        self.assertEqual(len(standings.load(self.output, catalog())['rows']), 4)

    def test_a_second_run_from_the_same_cache_leaves_both_files_as_they_are(self):
        self.run_import()
        before = {p.name: (p.read_bytes(), p.stat().st_ino) for p in self.output.iterdir()}
        self.assertEqual(self.run_import()['rows'], 4)
        self.assertEqual({p.name: (p.read_bytes(), p.stat().st_ino) for p in self.output.iterdir()}, before)

    def test_naming_leagues_without_update_rebuilds_the_folder_with_those_alone(self):
        self.run_import()
        summary = self.run_import('--event', '8')
        self.assertEqual([(r['event'], r['category']) for r in summary.pop('rejected_tables')], [('8', 'Women')])
        self.assertEqual(summary, {'events': 1, 'groups': 1, 'rows': 2, 'placeholders_skipped': 0, 'rejected': 1})
        self.assertEqual({r['event_id'] for r in self.published()}, {'ttscore-8'})
        self.assertEqual([c['event'] for c in self.manifest()['coverage']['standings']], ['8'])

    def test_update_reads_only_the_named_league_again_and_keeps_the_rest_of_the_folder(self):
        self.run_import()
        # A week later: a cache that holds league 7 alone, with one more result and a women's table that can be read.
        later = self.root/'later'
        again = self.league(later, '7', when='2026-11-27T07:00:00+00:00', Women=table('56', [(1, 'Club A - Club A', 1, 0, 0, 2)]),
                            Men=table('55', [(1, 'Club A - Club A', 3, 0, 0, 6), (3, 'Club Z - Club Z', 0, 3, 0, 3)]))
        summary = self.run_import('--event', '7', '--update', cache=later)
        self.assertEqual(summary, {'events': 2, 'groups': 3, 'rows': 5, 'placeholders_skipped': 0, 'rejected': 1, 'rejected_tables': []})
        self.assertEqual([(r['id'], r['points'], r['as_of']) for r in self.published()], [
            ('ttscore-standing-55-1', '6', '2026-11-27'), ('ttscore-standing-55-3', '3', '2026-11-27'),
            ('ttscore-standing-56-1', '2', '2026-11-27'),
            ('ttscore-standing-60-1', '2', '2026-11-20'), ('ttscore-standing-60-2', '1', '2026-11-20')])
        manifest = self.manifest()
        self.assertEqual([(c['event'], c['group'], c['as_of']) for c in manifest['coverage']['standings']],
                         [('7', '55', '2026-11-27'), ('7', '56', '2026-11-27'), ('8', '60', '2026-11-20')])
        # League 7's rejection went with the table that caused it; league 8's stays listed.
        self.assertEqual([(r['event'], r['category']) for r in manifest['coverage']['standing_rejections']], [('8', 'Women')])
        # A request made again replaces its record; league 8's records, which the later cache does not hold, are kept.
        self.assertEqual(sorted(manifest['requests']), self.cached())
        self.assertEqual({key: manifest['requests'][key]['retrieved_at'][:10] for key in self.keys.values()},
                         {key: '2026-11-27' if key in again.values() else '2026-11-20' for key in self.keys.values()})
        self.assertEqual(len(standings.load(self.output, catalog())['rows']), 5)
        # Later still, the men's table cannot be read. It is not taken off the site: its rows, its coverage entry
        # and the record of the response they came from all stay, and the run says which table it was.
        broken = self.root/'broken'
        self.league(broken, '7', when='2026-12-04T07:00:00+00:00', Men=table('55', self.UNREADABLE),
                    Women=table('56', [(1, 'Club A - Club A', 2, 0, 0, 4)]))
        summary = self.run_import('--event', '7', '--update', cache=broken)
        self.assertEqual([(r['event'], r['category']) for r in summary['rejected_tables']], [('7', 'Men')])
        self.assertEqual([(r['id'], r['points'], r['as_of']) for r in self.published()], [
            ('ttscore-standing-55-1', '6', '2026-11-27'), ('ttscore-standing-55-3', '3', '2026-11-27'),
            ('ttscore-standing-56-1', '4', '2026-12-04'),
            ('ttscore-standing-60-1', '2', '2026-11-20'), ('ttscore-standing-60-2', '1', '2026-11-20')])
        manifest = self.manifest()
        self.assertEqual([(c['event'], c['group'], c['as_of']) for c in manifest['coverage']['standings']],
                         [('7', '55', '2026-11-27'), ('7', '56', '2026-12-04'), ('8', '60', '2026-11-20')])
        self.assertEqual([(r['event'], r['category']) for r in manifest['coverage']['standing_rejections']], [('7', 'Men'), ('8', 'Women')])
        self.assertEqual(manifest['requests'][again[('7', 'Men')]]['retrieved_at'][:10], '2026-11-27')
        self.assertEqual(len(standings.load(self.output, catalog())['rows']), 5)

    def test_update_into_a_folder_that_holds_nothing_yet_writes_just_the_named_league(self):
        summary = self.run_import('--event', '8', '--update')
        self.assertEqual([(r['event'], r['category']) for r in summary.pop('rejected_tables')], [('8', 'Women')])
        self.assertEqual(summary, {'events': 1, 'groups': 1, 'rows': 2, 'placeholders_skipped': 0, 'rejected': 1})
        self.assertEqual([r['id'] for r in self.published()], ['ttscore-standing-60-1', 'ttscore-standing-60-2'])
        self.assertEqual(len(standings.load(self.output, catalog())['rows']), 2)

    def test_update_without_a_named_league_is_refused_before_anything_is_read(self):
        unused = self.root/'unused-cache'
        with self.assertRaises(SystemExit) as stop:
            self.run_import('--update', cache=unused)
        self.assertEqual(stop.exception.code, 2)
        self.assertIn('--update needs the leagues to refresh, given with --event', self.err.getvalue())
        self.assertFalse(unused.exists() or self.output.exists())  # no client was made, so no league was asked for

    def test_an_event_that_is_not_a_league_of_the_catalog_is_refused_before_anything_is_read(self):
        unused = self.root/'unused-cache'
        with self.assertRaisesRegex(SystemExit, r"Not league events in the catalog: \['9'\]"):
            self.run_import('--event', '7', '--event', '9', cache=unused)
        self.assertFalse(unused.exists() or self.output.exists())

    def test_a_response_missing_from_the_offline_cache_stops_the_run_and_leaves_the_folder_as_it_was(self):
        self.run_import()
        before = {p.name: p.read_bytes() for p in self.output.iterdir()}
        (self.cache/f"{self.keys['8', 'Men']}.body").unlink()
        with self.assertRaisesRegex(SourceAccessError, r'Offline cache miss: POST /tournament_groups_league\.php'):
            self.run_import()
        self.assertEqual({p.name: p.read_bytes() for p in self.output.iterdir()}, before)


class BuildTests(unittest.TestCase):
    def test_only_league_and_club_files_carry_standings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src', root/'src')
            base = catalog()
            base['fixtures'] = [{'id': 'f1', 'event_id': 'ttscore-8', 'home_club_id': CLUB_A, 'away_club_id': CLUB_A}]
            (root/'data'/'catalog.json').write_text(json.dumps(base))
            write_folder(root/'imports'/'standings', [standing('55', 1, 6), standing('55', 2, 4, club='Club Z', club_id='')])
            portable = build_site(root)
            hosted = (root/'dist'/'index.html').read_text()
            payload = json.loads(re.search(r'id="site-data">(.*?)</script>', hosted, re.S)[1])
            self.assertEqual(payload['standings'], [])
            self.assertEqual(payload['meta']['league_standings']['rows'], 2)
            league = json.loads((root/'dist'/payload['meta']['partitions']['event']['ttscore-7']).read_text())
            self.assertEqual([(r['club_name'], r['points']) for r in league['standings']], [('Club A', 6), ('Club Z', 4)])
            other = json.loads((root/'dist'/payload['meta']['partitions']['event']['ttscore-8']).read_text())
            self.assertNotIn('standings', other)
            # A club's file carries the whole table of each group it played in, to show its position.
            club = json.loads((root/'dist'/payload['meta']['partitions']['club'][CLUB_A]).read_text())
            self.assertEqual([r['club_name'] for r in club['standings']], ['Club A', 'Club Z'])
            offline = json.loads(re.search(r'id="site-data">(.*?)</script>', portable, re.S)[1])
            self.assertEqual(len(offline['standings']), 2)
            self.assertTrue((root/'dist'/'standings-provenance.json').exists())
            self.assertFalse((root/'standings-provenance.json').exists())
            self.assertEqual(portable, build_site(root))


if __name__ == '__main__':
    unittest.main()
