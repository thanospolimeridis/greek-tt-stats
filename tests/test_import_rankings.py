"""Adding ranking snapshots: a newer "latest" must not take over the request older rows cite (synthetic source only)."""
import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import import_rankings  # noqa: E402
import ranking_history  # noqa: E402
from ttscore import BASE, Importer, SourceAccessError, digest  # noqa: E402

SELECTOR = ('<select name="agecategoryid"><option value="15">Men</option></select>'
            '<select name="select-date"><option value="0">{latest} Latest</option>{older}</select>')
CLUB = Importer(None).club('Club')


def table(rows):
    """Ranking rows as (rank, number, name, points[, club]); the club defaults to "Club"."""
    return '<table>'+''.join(f'<tr><td>{rank}</td><td></td><td>{number}</td><td>{name}</td><td>{(club or ["Club"])[0]}</td><td></td><td></td><td>{points}</td></tr>'
                             for rank, number, name, points, *club in rows)+'</table>'


def key(path, form=None):
    request = {'url': BASE+path, 'method': 'POST' if form is not None else 'GET', 'form': form}
    return digest(json.dumps(request, sort_keys=True).encode()), request


def ranking_form(date):
    return {'customer': '24', 'getStats': '1', 'select-date': date, 'agecategoryid': '15'}


class FakeSource:
    """Answers the two ranking requests from fixed pages and records them like Client does."""

    def __init__(self, pages):
        self.pages, self.records = pages, {}

    def get(self, path, form=None):
        ident, request = key(path, form)
        body = self.pages[ident]
        self.records[ident] = {'request': request, 'retrieved_at': '2026-11-24T08:00:00+00:00',
                               'sha256': digest(body.encode()), 'bytes': len(body), 'status': 200}
        return body, ident


OCTOBER = [(1, '101', 'One', '900.5'), (2, '102', 'Two', '800.0')]
LATEST, _ = key('/customer_ranking.php', ranking_form('0'))
DATED, _ = key('/customer_ranking.php', ranking_form('2026-10-01'))
SELECTOR_KEY, _ = key('/customer_ranking.php?customer=24')


def held(folder):
    """A history holding the 1 October snapshot as it was imported while it was "latest"."""
    folder.mkdir(parents=True)
    rows = [{'id': f'httf-ranking-2026-10-01-15-{n}', 'player_id': f'httf-{n}', 'category': 'Men', 'date': '2026-10-01',
             'rank': str(rank), 'source_url': BASE+'/customer_ranking.php?customer=24', 'club_id': CLUB, 'points': points,
             'source_id': LATEST} for rank, n, _, points in OCTOBER]
    import_rankings.write_rows(folder/'rankings-2026.csv', ranking_history.COLUMNS, rows)
    import_rankings.write_rows(folder/'players.csv', ranking_history.PLAYER_COLUMNS, [
        {'id': 'httf-102', 'name': 'Two', 'aliases': '', 'club_as_of': '2026-10-01', 'club_id': CLUB,
         'identity_basis': 'federation_registration', 'source_id': LATEST}])
    _, request = key('/customer_ranking.php', ranking_form('0'))
    manifest = {'adapter': import_rankings.ADAPTER,
                'requests': {LATEST: {'request': request, 'retrieved_at': '2026-11-20T10:00:00+00:00', 'sha256': 'old'}},
                'coverage': {'rankings': [{'category': 'Men', 'date': '2026-10-01', 'rows': 2, 'source_id': LATEST}]},
                'csv_sha256': {p.name: digest(p.read_bytes()) for p in sorted(folder.glob('*.csv'))}}
    (folder/'provenance.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)+'\n')


CATALOG = {'players': [{'id': 'httf-101', 'name': 'One', 'aliases': '', 'club_id': CLUB, 'source_id': 'b'}],
           'clubs': [{'id': CLUB, 'name': 'Club'}], 'rankings': [],
           'meta': {'provenance': {'coverage': {'rankings': []}}}}


class LatestSnapshotTests(unittest.TestCase):
    def run_import(self, folder, pages):
        source = FakeSource(pages)
        argv = ['import_rankings.py', '--imports', str(folder.parent), '--history', str(folder), '--cache', str(folder.parent/'cache'),
                '--category', '15', '--since', '2026-10-01']
        with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: CATALOG), \
                patch.object(import_rankings, 'Client', lambda *a: source), patch('builtins.print'):
            import_rankings.main()
        return source

    def pages(self, dated_rows):
        return {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older='<option value="2026-10-01">2026-10-01</option>'),
                LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')]),
                DATED: table(dated_rows)}

    def test_a_newer_latest_moves_the_older_snapshot_to_its_dated_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            source = self.run_import(folder, self.pages(OCTOBER))
            manifest = json.loads((folder/'provenance.json').read_text())
            with (folder/'rankings-2026.csv').open(encoding='utf-8', newline='') as f:
                cites = {(r['date'], r['player_id']): r['source_id'] for r in csv.DictReader(f)}
            with (folder/'players.csv').open(encoding='utf-8', newline='') as f:
                players = {r['id']: r['source_id'] for r in csv.DictReader(f)}
            ranking_history.load(folder, CATALOG)
        self.assertEqual(cites, {('2026-10-01', 'httf-101'): DATED, ('2026-10-01', 'httf-102'): DATED,
                                 ('2026-10-30', 'httf-101'): LATEST, ('2026-10-30', 'httf-102'): LATEST})
        self.assertEqual(players, {'httf-102': DATED})
        self.assertEqual([(c['date'], c['source_id']) for c in manifest['coverage']['rankings']],
                         [('2026-10-01', DATED), ('2026-10-30', LATEST)])
        # Each cited request is recorded as the response that holds its rows.
        self.assertEqual(manifest['requests'][LATEST], source.records[LATEST])
        self.assertEqual(manifest['requests'][DATED]['request']['form']['select-date'], '2026-10-01')

    def test_a_dated_snapshot_that_differs_from_the_published_rows_stops_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            with self.assertRaisesRegex(SystemExit, 'no longer matches the published rows'):
                self.run_import(folder, self.pages([(1, '101', 'One', '900.5'), (2, '102', 'Two', '799.0')]))
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_a_category_not_asked_for_keeps_its_latest_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            women, _ = key('/customer_ranking.php', {**ranking_form('0'), 'agecategoryid': '10'})
            pages = {SELECTOR_KEY: SELECTOR.replace('</option></select>', '</option><option value="10">Women</option></select>', 1)
                     .format(latest='2026-10-30', older='<option value="2026-10-01">2026-10-01</option>'),
                     women: table([(1, '101', 'One', '700.0')])}
            source = FakeSource(pages)  # holds no Men pages: asking for them would fail
            argv = ['import_rankings.py', '--imports', tmp, '--history', str(folder), '--cache', tmp+'/cache',
                    '--category', '10', '--since', '2026-10-30']
            with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: CATALOG), \
                    patch.object(import_rankings, 'Client', lambda *a: source), patch('builtins.print'):
                import_rankings.main()
            manifest = json.loads((folder/'provenance.json').read_text())
        self.assertEqual(manifest['requests'][LATEST]['sha256'], 'old')
        self.assertEqual([(c['category'], c['date'], c['source_id']) for c in manifest['coverage']['rankings']],
                         [('Men', '2026-10-01', LATEST), ('Women', '2026-10-30', women)])

    def replace(self, folder, latest_rows, *extra):
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-01', older=''), LATEST: table(latest_rows)}
        source = FakeSource(pages)
        argv = ['import_rankings.py', '--imports', str(folder.parent), '--history', str(folder), '--cache', str(folder.parent/'cache'),
                '--category', '15', '--since', '2026-10-30', '--replace', '15:2026-10-01', *extra]
        with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: CATALOG), \
                patch.object(import_rankings, 'Client', lambda *a: source), patch('builtins.print'):
            import_rankings.main()
        return source

    def test_a_corrected_snapshot_replaces_the_held_one_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            corrected = [(1, '101', 'One', '900.5'), (2, '103', 'Three', '850.0'), (3, '102', 'Two', '800.0')]
            source = self.replace(folder, corrected)
            manifest = json.loads((folder/'provenance.json').read_text())
            with (folder/'rankings-2026.csv').open(encoding='utf-8', newline='') as f:
                rows = {r['player_id']: (r['rank'], r['source_id']) for r in csv.DictReader(f)}
            with (folder/'players.csv').open(encoding='utf-8', newline='') as f:
                players = sorted(r['id'] for r in csv.DictReader(f))
            ranking_history.load(folder, CATALOG)
        self.assertEqual(rows, {'httf-101': ('1', LATEST), 'httf-103': ('2', LATEST), 'httf-102': ('3', LATEST)})
        self.assertEqual(players, ['httf-102', 'httf-103'])
        self.assertEqual(manifest['coverage']['rankings'], [{'category': 'Men', 'date': '2026-10-01', 'rows': 3, 'source_id': LATEST}])
        self.assertEqual(manifest['requests'][LATEST], source.records[LATEST])

    def test_a_replacement_that_drops_a_ranking_only_player_or_is_rejected_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            with self.assertRaisesRegex(SystemExit, 'httf-102 citing a response without them'):
                self.replace(folder, [(1, '101', 'One', '900.5')])
            with self.assertRaisesRegex(SystemExit, 'Could not read Men 2026-10-01 again'):  # a malformed row rejects it whole
                self.replace(folder, [(1, '101', 'One', '900.5'), (2, '102', 'Two', '800.0'), ('x', '105', 'Five', '1.0')])
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(SystemExit, 'pass --category 10'):
            folder = Path(tmp)/'ranking-history'
            held(folder)
            self.replace(folder, OCTOBER, '--replace', '10:2026-10-01')

    def with_exception(self, tmp, player='httf-102'):
        path = Path(tmp)/'exceptions.json'
        path.write_text(json.dumps({'version': 1, 'clubs': [{'player_id': player, 'source_club': '2010',
                                                             'reviewed': '2026-11-26', 'evidence': 'a year in the club field'}]}))
        return path

    def test_a_reviewed_source_club_error_is_published_without_a_club_and_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            # The source now shows "2010" for httf-102 in the new list and in its dated 1 October list.
            pages = self.pages([(1, '101', 'One', '900.5'), (2, '102', 'Two', '800.0', '2010')])
            pages[LATEST] = table([(1, '102', 'Two', '950.0', '2010'), (2, '101', 'One', '910.0')])
            source = FakeSource(pages)
            argv = ['import_rankings.py', '--imports', tmp, '--history', str(folder), '--cache', tmp+'/cache', '--category', '15',
                    '--since', '2026-10-01', '--exceptions', str(self.with_exception(tmp))]
            with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: CATALOG), \
                    patch.object(import_rankings, 'Client', lambda *a: source), patch('builtins.print'):
                import_rankings.main()
            manifest = json.loads((folder/'provenance.json').read_text())
            with (folder/'rankings-2026.csv').open(encoding='utf-8', newline='') as f:
                clubs = {(r['date'], r['player_id']): (r['club_id'], r['source_id']) for r in csv.DictReader(f)}
            ranking_history.load(folder, CATALOG)
        self.assertEqual(clubs, {('2026-10-01', 'httf-101'): (CLUB, DATED), ('2026-10-01', 'httf-102'): (CLUB, DATED),
                                 ('2026-10-30', 'httf-101'): (CLUB, LATEST), ('2026-10-30', 'httf-102'): ('', LATEST)})
        self.assertEqual(manifest['coverage']['source_exceptions'], [
            {'category': 'Men', 'date': '2026-10-01', 'player_id': 'httf-102', 'row': 'httf-ranking-2026-10-01-15-102',
             'source_club': '2010', 'published_club_id': CLUB,
             'published_club_from': {'retrieved_at': '2026-11-20T10:00:00+00:00', 'sha256': 'old'}},
            {'category': 'Men', 'date': '2026-10-30', 'player_id': 'httf-102', 'row': 'httf-ranking-2026-10-30-15-102',
             'source_club': '2010', 'published_club_id': ''}])

    def test_without_a_reviewed_exception_the_club_error_still_stops_or_rejects(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            held(folder)
            pages = self.pages([(1, '101', 'One', '900.5'), (2, '102', 'Two', '800.0', '2010')])
            with self.assertRaisesRegex(SystemExit, 'no longer matches the published rows'):
                argv_exceptions = str(self.with_exception(tmp, player='httf-101'))  # an entry for someone else does not apply
                source = FakeSource(pages)
                argv = ['import_rankings.py', '--imports', tmp, '--history', str(folder), '--cache', tmp+'/cache', '--category', '15',
                        '--since', '2026-10-01', '--exceptions', argv_exceptions]
                with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: CATALOG), \
                        patch.object(import_rankings, 'Client', lambda *a: source), patch('builtins.print'):
                    import_rankings.main()

    def test_exception_entries_must_be_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'exceptions.json'
            path.write_text(json.dumps({'version': 1, 'clubs': [{'player_id': 'httf-1', 'source_club': '2010', 'reviewed': '2026-11-26'}]}))
            with self.assertRaisesRegex(import_rankings.DataError, 'needs exactly'):
                import_rankings.load_exceptions(path)
            self.assertEqual(import_rankings.load_exceptions(Path(tmp)/'absent.json'), {})

    def test_a_snapshot_still_offered_only_as_latest_stays_put(self):
        manifest = {'requests': {LATEST: {'request': {'form': {'select-date': '0'}}}},
                    'coverage': {'rankings': [{'category': 'Men', 'date': '2026-10-01', 'source_id': LATEST}]}}
        self.assertEqual(import_rankings.superseded_latest(manifest, [('2026-08-01', '2026-08-01'), ('2026-10-01', 'latest')]), [])
        self.assertEqual(len(import_rankings.superseded_latest(manifest, [('2026-10-01', '2026-10-01'), ('2026-10-30', 'latest')])), 1)


OTHER = Importer(None).club('Other')
SEPTEMBER, _ = key('/customer_ranking.php', ranking_form('2026-09-01'))
NEW_PLAYER = {'id': 'httf-103', 'name': 'Three', 'aliases': '', 'source_id': DATED, 'identity_basis': 'federation_registration'}


def dated(*dates):
    """The selector's older dates, each offered under its own value."""
    return ''.join(f'<option value="{date}">{date}</option>' for date in dates)


class ImportCommandTests(unittest.TestCase):
    """main() over a history in a temporary folder. The source is FakeSource, which fails on any request it was not given."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)/'ranking-history'

    def run_import(self, pages, *options, catalog=CATALOG, source=FakeSource):
        """The lines main() prints, the last one read as its summary. Every path option points into the temporary folder."""
        tmp, out = self.tmp.name, io.StringIO()
        argv = ['import_rankings.py', '--imports', tmp, '--history', str(self.folder), '--cache', tmp+'/cache',
                '--exceptions', tmp+'/no-exceptions.json', '--category', '15', *options]
        with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: catalog), \
                patch.object(import_rankings, 'Client', lambda *a: source(pages)), contextlib.redirect_stdout(out):
            import_rankings.main()
        *lines, summary = out.getvalue().splitlines()
        return lines, json.loads(summary)

    def files(self):
        return {p.name: p.read_bytes() for p in self.folder.iterdir()}

    def manifest(self):
        return json.loads((self.folder/'provenance.json').read_text(encoding='utf-8'))

    def players(self):
        return import_rankings.read_rows(self.folder/'players.csv')

    def test_the_first_import_creates_the_history_with_its_shard_its_players_and_its_manifest(self):
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=''), LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')])}
        lines, summary = self.run_import(pages, '--since', '2026-10-01')
        self.assertEqual(lines, ['1 snapshots to add', 'Added Men 2026-10-30 2'])
        self.assertEqual(summary, {'snapshots_added': 1, 'rejected': 0, 'ranking_rows': 2, 'players_added': 1, 're_cited': 0,
                                   'replaced': 0, 'exceptions_applied': 0, 'rejected_snapshots': [], 'updated': [],
                                   'players_dropped': 0, 'unknown_clubs': {}, 'changes': 1, 'written': True})
        self.assertEqual(sorted(self.files()), ['players.csv', 'provenance.json', 'rankings-2026.csv'])
        history = ranking_history.load(self.folder, CATALOG)
        self.assertEqual([(r['player_id'], r['rank'], r['points'], r['source_id']) for r in history['rankings']],
                         [('httf-101', 2, 910.0, LATEST), ('httf-102', 1, 950.0, LATEST)])
        self.assertEqual([p['id'] for p in self.players()], ['httf-102'])  # httf-101 is the collector's: not added again
        manifest = self.manifest()
        self.assertEqual((manifest['adapter'], sorted(manifest['requests'])), (import_rankings.ADAPTER, sorted([SELECTOR_KEY, LATEST])))
        self.assertEqual(manifest['coverage'], {'rankings': [{'category': 'Men', 'date': '2026-10-30', 'rows': 2, 'source_id': LATEST}]})

    def test_limit_stops_after_that_many_snapshots_oldest_first(self):
        # No "latest" page is given: asking for the second snapshot would fail.
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01')), DATED: table(OCTOBER)}
        lines, summary = self.run_import(pages, '--limit', '1')
        self.assertEqual((lines[0], summary['snapshots_added']), ('1 snapshots to add', 1))
        self.assertEqual([(c['date'], c['source_id']) for c in self.manifest()['coverage']['rankings']], [('2026-10-01', DATED)])

    def test_an_athlete_new_in_two_snapshots_of_one_run_is_added_once_with_the_newest_club_and_both_names(self):
        catalog = {**CATALOG, 'clubs': [*CATALOG['clubs'], {'id': OTHER, 'name': 'Other'}]}
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01')),
                 DATED: table([(1, '103', 'Three', '700.0')]), LATEST: table([(1, '103', 'Three Renamed', '750.0', 'Other')])}
        _, summary = self.run_import(pages, catalog=catalog)
        self.assertEqual((summary['snapshots_added'], summary['players_added']), (2, 1))
        self.assertEqual(self.players(), [{'id': 'httf-103', 'name': 'Three Renamed', 'aliases': 'Three', 'club_as_of': '2026-10-30',
                                           'club_id': OTHER, 'identity_basis': 'federation_registration', 'source_id': LATEST}])
        self.assertEqual(len(ranking_history.load(self.folder, catalog)['rankings']), 2)

    def test_a_later_sighting_without_a_club_keeps_the_club_already_known_and_adds_its_name(self):
        known = {**NEW_PLAYER, 'aliases': 'Tria', 'club_id': CLUB, 'club_as_of': '2026-10-01'}
        later = {**NEW_PLAYER, 'name': 'Three Renamed', 'source_id': LATEST}  # no club in the list, so no club date either
        self.assertEqual(import_rankings.merge_player(known, later), {**known, 'aliases': 'Three Renamed|Tria'})
        self.assertEqual(import_rankings.merge_player(known, {**NEW_PLAYER, 'source_id': LATEST}), known)  # the same name is no alias
        moved = {**later, 'club_id': OTHER, 'club_as_of': '2026-10-01'}  # a tie goes to the snapshot read last
        self.assertEqual(import_rankings.merge_player(known, moved), {**moved, 'aliases': 'Three|Tria'})

    def test_snapshots_that_fail_validation_are_left_out_whole_and_listed_in_coverage(self):
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01', '2026-09-01')),
                 SEPTEMBER: table([(1, '101', 'One', '900.5'), ('x', '104', 'Four', '1.0')]),
                 DATED: table(OCTOBER),
                 LATEST: table([(1, '101', 'One', '910.0'), (2, '105', 'Five', '800.0', 'A club the collector has not seen')])}
        lines, summary = self.run_import(pages)
        self.assertEqual((summary['snapshots_added'], summary['rejected'], summary['ranking_rows'], summary['players_added']), (1, 2, 2, 1))
        self.assertEqual(lines[1:], ['Rejected Men 2026-09-01 Malformed ranking row; snapshot rejected', 'Added Men 2026-10-01 2',
                                     'Rejected Men 2026-10-30 unknown club'])
        manifest = self.manifest()
        self.assertEqual([c['date'] for c in manifest['coverage']['rankings']], ['2026-10-01'])
        self.assertEqual(manifest['coverage']['ranking_rejections'], [
            {'category': 'Men', 'date': '2026-09-01', 'reason': 'Malformed ranking row; snapshot rejected'},
            {'category': 'Men', 'date': '2026-10-30', 'reason': 'club not in the collector catalog'}])
        # The summary names them too, so whoever started the import can stop for review.
        self.assertEqual(summary['rejected_snapshots'], manifest['coverage']['ranking_rejections'])
        # Nothing of a rejected snapshot is kept: no row, and no athlete first seen in it.
        self.assertEqual({r['date'] for r in ranking_history.load(self.folder, CATALOG)['rankings']}, {'2026-10-01'})
        self.assertEqual([p['id'] for p in self.players()], ['httf-102'])

    def test_a_snapshot_rejected_again_is_listed_once_and_not_at_all_once_it_is_imported(self):
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01', '2026-09-01')),
                 SEPTEMBER: table([(1, '101', 'One', '900.5'), ('x', '104', 'Four', '1.0')]),
                 DATED: table(OCTOBER), LATEST: table([(1, '101', 'One', '910.0'), (2, '102', 'Two', '805.0')])}
        self.run_import(pages)
        self.assertEqual(self.manifest()['coverage']['ranking_rejections'],
                         [{'category': 'Men', 'date': '2026-09-01', 'reason': 'Malformed ranking row; snapshot rejected'}])
        before = self.files()
        lines, summary = self.run_import(pages)  # the next run tries the snapshot again and rejects it again
        self.assertEqual((lines, summary['rejected']), (['1 snapshots to add', 'Rejected Men 2026-09-01 Malformed ranking row; snapshot rejected'], 1))
        self.assertEqual(self.files(), before)  # the same rejection is not listed a second time, so nothing changes
        # The summary is about this run: the list was rejected again, so it is named again.
        self.assertEqual(summary['rejected_snapshots'], [{'category': 'Men', 'date': '2026-09-01', 'reason': 'Malformed ranking row; snapshot rejected'}])
        # The source corrects its list: the snapshot is imported, and it is no longer listed as left out.
        _, summary = self.run_import({**pages, SEPTEMBER: table([(1, '101', 'One', '900.5'), (2, '102', 'Two', '780.0')])})
        self.assertEqual((summary['snapshots_added'], summary['rejected'], summary['rejected_snapshots']), (1, 0, []))
        coverage = self.manifest()['coverage']
        self.assertEqual(([c['date'] for c in coverage['rankings']], 'ranking_rejections' in coverage),
                         (['2026-09-01', '2026-10-01', '2026-10-30'], False))

    def test_a_source_that_cannot_be_read_stops_the_import_instead_of_rejecting_the_snapshot(self):
        class Unreachable(FakeSource):
            def get(self, path, form=None):
                if form == ranking_form('2026-10-01'):
                    raise SourceAccessError('Network retrieval failed: '+path)
                return super().get(path, form)
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01', '2026-09-01')),
                 SEPTEMBER: table([(1, '101', 'One', '900.5'), (2, '102', 'Two', '780.0')]), LATEST: table(OCTOBER)}
        with self.assertRaisesRegex(SourceAccessError, 'Network retrieval failed: /customer_ranking.php'):
            self.run_import(pages, source=Unreachable)
        self.assertFalse(self.folder.exists())  # not even the snapshot read before the outage is written

    def test_a_category_the_source_does_not_offer_is_refused_and_nothing_is_written(self):
        held(self.folder)
        before = self.files()
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01'))}
        with self.assertRaisesRegex(SystemExit, r"Unknown ranking categories: \['99'\]"):
            self.run_import(pages, '--category', '99')
        self.assertEqual(self.files(), before)

    def test_replacing_a_snapshot_the_history_does_not_hold_is_refused(self):
        held(self.folder)
        before = self.files()
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-01', older='')}
        with self.assertRaisesRegex(SystemExit, '--replace 15:2026-09-01: .* holds no Men snapshot of 2026-09-01'):
            self.run_import(pages, '--replace', '15:2026-09-01')
        self.assertEqual(self.files(), before)

    def test_a_superseded_snapshot_that_cannot_be_read_by_its_date_stops_before_anything_is_written(self):
        held(self.folder)
        before = self.files()
        pages = {SELECTOR_KEY: SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01')),
                 LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')]), DATED: table([])}
        with self.assertRaisesRegex(SystemExit, 'Could not read the Men ranking of 2026-10-01 by its date: Empty ranking snapshot'):
            self.run_import(pages)
        self.assertEqual(self.files(), before)

    def test_one_request_cited_by_several_snapshots_is_left_for_review(self):
        held(self.folder)
        before = self.files()
        with self.assertRaisesRegex(import_rankings.DataError, f'Request {LATEST[:12]} was cited by several snapshots; review by hand'):
            import_rankings.recite(self.folder, {(LATEST, 'Men', '2026-10-01'): DATED, (LATEST, 'Men', '2026-09-01'): SEPTEMBER})
        self.assertEqual(self.files(), before)


class FollowLatestTests(unittest.TestCase):
    """--follow-latest: the source's newest list is a live view, so a list held from "latest" is provisional."""

    setUp = ImportCommandTests.setUp
    run_import = ImportCommandTests.run_import
    files = ImportCommandTests.files
    manifest = ImportCommandTests.manifest
    players = ImportCommandTests.players
    STILL_LATEST = SELECTOR.format(latest='2026-10-01', older='')
    NEWER = SELECTOR.format(latest='2026-10-30', older=dated('2026-10-01'))

    def rows(self):
        return {(r['date'], r['player_id']): (r['rank'], r['points'], r['club_id'], r['source_id'])
                for r in import_rankings.read_rows(self.folder/'rankings-2026.csv')}

    def follow(self, pages, *options):
        return self.run_import(pages, '--since', '2026-10-01', '--follow-latest', *options)

    def test_a_latest_list_that_has_not_changed_is_not_rewritten(self):
        held(self.folder)
        before = self.files()
        lines, summary = self.follow({SELECTOR_KEY: self.STILL_LATEST, LATEST: table(OCTOBER)})
        self.assertEqual((summary['changes'], summary['updated'], summary['snapshots_added']), (0, [], 0))
        after = self.files()
        self.assertEqual({n: after[n] for n in after if n != 'provenance.json'}, {n: before[n] for n in before if n != 'provenance.json'})
        self.assertEqual(self.manifest()['requests'][LATEST]['sha256'], 'old')  # the rows still cite the response they came from
        self.assertEqual(self.manifest()['coverage']['rankings'], [{'category': 'Men', 'date': '2026-10-01', 'rows': 2, 'source_id': LATEST}])

    def test_a_latest_list_that_changed_under_the_same_date_is_replaced_whole(self):
        held(self.folder)
        grown = [(1, '101', 'One', '900.5'), (2, '103', 'Three', '850.0'), (3, '102', 'Two', '800.0')]
        lines, summary = self.follow({SELECTOR_KEY: self.STILL_LATEST, LATEST: table(grown)})
        self.assertEqual(lines[-1], 'Updated Men 2026-10-01 3')
        self.assertEqual(summary['updated'], [{'category': 'Men', 'date': '2026-10-01', 'final': False, 'added': 1, 'removed': 0, 'changed': 1}])
        self.assertEqual((summary['changes'], summary['snapshots_added'], summary['players_added']), (1, 0, 1))
        self.assertEqual(self.rows(), {('2026-10-01', 'httf-101'): ('1', '900.5', CLUB, LATEST), ('2026-10-01', 'httf-103'): ('2', '850.0', CLUB, LATEST),
                                       ('2026-10-01', 'httf-102'): ('3', '800.0', CLUB, LATEST)})
        self.assertEqual(self.manifest()['coverage']['rankings'], [{'category': 'Men', 'date': '2026-10-01', 'rows': 3, 'source_id': LATEST}])
        self.assertNotEqual(self.manifest()['requests'][LATEST]['sha256'], 'old')
        ranking_history.load(self.folder, CATALOG)

    def test_when_a_newer_date_appears_the_dated_list_is_taken_over_as_final_even_if_it_differs(self):
        held(self.folder)
        final = [(1, '101', 'One', '900.5'), (2, '103', 'Three', '850.0'), (3, '102', 'Two', '800.0')]
        pages = {SELECTOR_KEY: self.NEWER, DATED: table(final), LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')])}
        lines, summary = self.follow(pages)
        self.assertEqual((summary['snapshots_added'], summary['changes']), (1, 2))
        self.assertEqual(summary['updated'], [{'category': 'Men', 'date': '2026-10-01', 'final': True, 'added': 1, 'removed': 0, 'changed': 1}])
        rows = self.rows()
        self.assertEqual({k: v[3] for k, v in rows.items()}, {('2026-10-01', 'httf-101'): DATED, ('2026-10-01', 'httf-103'): DATED, ('2026-10-01', 'httf-102'): DATED,
                                                             ('2026-10-30', 'httf-101'): LATEST, ('2026-10-30', 'httf-102'): LATEST})
        # httf-102 is still cited to the newest request, whose response lists them too.
        self.assertEqual({p['id']: p['source_id'] for p in self.players()}, {'httf-102': LATEST, 'httf-103': DATED})
        self.assertEqual([(c['date'], c['rows'], c['source_id']) for c in self.manifest()['coverage']['rankings']],
                         [('2026-10-01', 3, DATED), ('2026-10-30', 2, LATEST)])
        ranking_history.load(self.folder, CATALOG)
        # A dated list is final: the next run reads only the newest one again, and finds it unchanged.
        before = self.files()
        _, again = self.follow({SELECTOR_KEY: self.NEWER, LATEST: pages[LATEST]})
        self.assertEqual((again['changes'], {n: b for n, b in self.files().items() if n != 'provenance.json'}),
                         (0, {n: b for n, b in before.items() if n != 'provenance.json'}))

    def test_a_dated_list_that_matches_is_only_moved_to_its_dated_request(self):
        held(self.folder)
        pages = {SELECTOR_KEY: self.NEWER, DATED: table(OCTOBER), LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')])}
        _, summary = self.follow(pages)
        self.assertEqual((summary['updated'], summary['snapshots_added']), ([], 1))
        self.assertEqual({k[0]: v[3] for k, v in self.rows().items()}, {'2026-10-01': DATED, '2026-10-30': LATEST})

    def test_a_club_the_archive_does_not_know_leaves_the_row_without_a_club_and_is_reported(self):
        held(self.folder)
        grown = [(1, '101', 'One', '900.5'), (2, '102', 'Two', '800.0'), (3, '104', 'Four', '200', 'New Club')]
        _, summary = self.follow({SELECTOR_KEY: self.STILL_LATEST, LATEST: table(grown)})
        self.assertEqual((summary['rejected'], summary['unknown_clubs']), (0, {'New Club': 1}))
        self.assertEqual(self.rows()[('2026-10-01', 'httf-104')], ('3', '200', '', LATEST))
        self.assertEqual({p['id']: p['club_id'] for p in self.players()}, {'httf-102': CLUB, 'httf-104': ''})
        self.assertEqual(self.manifest()['coverage']['unknown_clubs'], [{'club': 'New Club', 'category': 'Men', 'date': '2026-10-01', 'rows': 1}])
        ranking_history.load(self.folder, CATALOG)

    def test_a_list_that_lost_a_large_share_of_its_athletes_is_not_taken_over(self):
        held(self.folder)
        before = self.files()
        _, summary = self.follow({SELECTOR_KEY: self.STILL_LATEST, LATEST: table([(1, '101', 'One', '900.5')])})  # 1 of 2 left
        self.assertEqual((summary['changes'], summary['rejected_snapshots'][0]['reason']),
                         (0, '1 athletes against 2 in the list of 2026-10-01; looks like a fault at the source'))
        self.assertEqual(self.files()['rankings-2026.csv'], before['rankings-2026.csv'])
        self.assertEqual(self.manifest()['requests'][LATEST]['sha256'], 'old', 'the held list keeps citing the response it came from')
        # A new date whose list is far smaller than the newest one held is refused the same way.
        _, summary = self.follow({SELECTOR_KEY: self.NEWER, DATED: table(OCTOBER), LATEST: table([(1, '101', 'One', '1.0')])})
        self.assertEqual([(r['date'], r['reason'][:12]) for r in summary['rejected_snapshots']], [('2026-10-30', '1 athletes a')])
        self.assertEqual(summary['snapshots_added'], 0)

    def test_an_athlete_no_list_holds_any_more_is_dropped_and_one_still_listed_is_cited_again(self):
        held(self.folder)
        rows = import_rankings.read_rows(self.folder/'rankings-2026.csv')
        import_rankings.write_rows(self.folder/'rankings-2026.csv', ranking_history.COLUMNS,
                                   [r for r in rows if r['player_id'] != 'httf-102'])  # the list that had httf-102 was replaced without them
        self.assertEqual((import_rankings.settle_players(self.folder), self.players()), (1, []))
        held(Path(self.tmp.name)/'again')
        other = Path(self.tmp.name)/'again'
        rows = import_rankings.read_rows(other/'rankings-2026.csv')
        import_rankings.write_rows(other/'rankings-2026.csv', ranking_history.COLUMNS,
                                   [{**r, 'source_id': DATED} if r['player_id'] == 'httf-102' else r for r in rows])
        self.assertEqual(import_rankings.settle_players(other), 0)
        self.assertEqual([p['source_id'] for p in import_rankings.read_rows(other/'players.csv')], [DATED], 'cited to the list that has them')

    def test_an_athlete_missing_from_the_final_list_stays_cited_to_a_list_that_has_them(self):
        held(self.folder)
        pages = {SELECTOR_KEY: self.NEWER, DATED: table([(1, '101', 'One', '900.5')]), LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')])}
        _, summary = self.follow(pages)
        self.assertEqual((summary['players_dropped'], {p['id']: p['source_id'] for p in self.players()}), (0, {'httf-102': LATEST}))
        ranking_history.load(self.folder, CATALOG)

    def test_a_dated_list_that_cannot_be_read_leaves_that_category_exactly_as_it_was(self):
        held(self.folder)
        before = self.files()
        # No newest list is given: asking for it would fail, because the held rows still cite that request.
        _, summary = self.follow({SELECTOR_KEY: self.NEWER, DATED: table([])})
        self.assertEqual((summary['rejected_snapshots'], summary['changes']),
                         ([{'category': 'Men', 'date': '2026-10-01', 'reason': 'Empty ranking snapshot'}], 0))
        self.assertEqual(self.rows(), {('2026-10-01', 'httf-101'): ('1', '900.5', CLUB, LATEST), ('2026-10-01', 'httf-102'): ('2', '800.0', CLUB, LATEST)})
        self.assertEqual(self.files()['rankings-2026.csv'], before['rankings-2026.csv'])
        self.assertEqual(self.manifest()['requests'][LATEST]['sha256'], 'old')

    def test_check_works_everything_out_and_writes_nothing(self):
        held(self.folder)
        before = self.files()
        grown = [(1, '101', 'One', '900.5'), (2, '103', 'Three', '850.0'), (3, '102', 'Two', '800.0')]
        _, summary = self.follow({SELECTOR_KEY: self.STILL_LATEST, LATEST: table(grown)}, '--check')
        self.assertEqual((summary['changes'], summary['written'], self.files()), (1, False, before))

    def test_an_interrupted_write_is_seen_and_the_next_run_completes_it(self):
        held(self.folder)
        pages = {SELECTOR_KEY: self.NEWER, DATED: table(OCTOBER), LATEST: table([(1, '102', 'Two', '950.0'), (2, '101', 'One', '910.0')])}
        real, calls = Path.replace, []

        def dying(path, target):
            calls.append(Path(target).name)
            if Path(target).name == 'provenance.json':
                raise KeyboardInterrupt('power lost')
            return real(path, target)
        with patch.object(Path, 'replace', dying), self.assertRaises(KeyboardInterrupt):
            self.follow(pages)
        self.assertEqual(calls[-1], 'provenance.json')  # the manifest is written last
        with self.assertRaisesRegex(import_rankings.DataError, 'CSV hashes do not match'):
            ranking_history.load(self.folder, CATALOG)  # the interruption cannot pass for a finished import
        _, summary = self.follow(pages)
        self.assertEqual(sorted(k[0] for k in self.rows()), ['2026-10-01', '2026-10-01', '2026-10-30', '2026-10-30'])
        ranking_history.load(self.folder, CATALOG)


class ExceptionFileTests(unittest.TestCase):
    ENTRY = {'player_id': 'httf-1', 'source_club': '2010', 'reviewed': '2026-11-26', 'evidence': 'a year in the club field'}

    def load(self, spec):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'exceptions.json'
            path.write_text(json.dumps(spec), encoding='utf-8')
            return import_rankings.load_exceptions(path)

    def test_entries_are_found_by_athlete_and_the_club_the_source_shows(self):
        other = {**self.ENTRY, 'source_club': '2011'}
        self.assertEqual(self.load({'version': 1, 'note': 'reviewed by hand', 'clubs': [self.ENTRY, other]}),
                         {('httf-1', '2010'): self.ENTRY, ('httf-1', '2011'): other})
        self.assertEqual(self.load({'version': 1}), {})

    def test_another_version_or_an_unknown_section_is_refused(self):
        for spec in ({'version': 2, 'clubs': [self.ENTRY]}, {'clubs': [self.ENTRY]}, {'version': 1, 'clubs': [], 'players': []}):
            with self.subTest(spec=spec), self.assertRaisesRegex(import_rankings.DataError, r'exceptions\.json: unsupported format'):
                self.load(spec)

    def test_an_athlete_listed_twice_for_the_same_source_club_is_refused(self):
        with self.assertRaisesRegex(import_rankings.DataError, r"exceptions\.json: httf-1 listed twice for '2010'"):
            self.load({'version': 1, 'clubs': [self.ENTRY, {**self.ENTRY, 'evidence': 'seen again'}]})


if __name__ == '__main__':
    unittest.main()
