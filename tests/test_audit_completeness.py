"""Offline completeness checks on synthetic source pages only."""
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
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the shared fixtures
from audit_completeness import Audit, Cache, Page, bracket, compact_points, digest, main, options, rubbers, valid_games  # noqa: E402
from offline_release import DAY, LATEST, OLDER, POST, Release  # noqa: E402


class OfflineAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.audit = Audit(self.root/'imports', self.root/'capture')
        self.audit.cutoff = '2026-12-13'
        self.audit.cutoffs = {}
        self.audit.deferred = set()

    def page(self, name, args, data):
        file = self.root/(str(len(list(self.root.iterdir())))+'.body')
        file.write_text(data)
        return Page(file.stem, name, args, file, digest(file.read_bytes()))

    def test_exact_generation_and_tamper(self):
        req = dict(method='GET', form=None, url='https://app.ttscore.io/test?group=7')
        key = digest(json.dumps(req, sort_keys=True).encode())
        meta = dict(request=req, status=200, bytes=2, sha256=digest(b'ok'), retrieved_at='new')
        for d, when in [('ttscore','old'),('refresh/today/cache','new')]:
            path = self.root/d
            path.mkdir(parents=True)
            (path/(key+'.json')).write_text(json.dumps(dict(meta, retrieved_at=when)))
            (path/(key+'.body')).write_bytes(b'ok')
        cache = Cache(self.root)
        self.assertEqual(cache.verify(key, meta).path.parent, path)
        (path/(key+'.body')).write_bytes(b'no')
        with self.assertRaisesRegex(ValueError, 'missing_or_corrupt'):
            cache.verify(key, meta)
        with self.assertRaisesRegex(ValueError, 'invalid_request'):
            cache.verify('a'*64, meta)

    def test_no_overwrite(self):
        for out in ['capture/new', 'imports/new', '.']:
            args = ['audit', '--imports', str(self.root/'imports'), '--capture', str(self.root/'capture'),
                    '--out', str(self.root/out)]
            with patch.object(sys, 'argv', args), patch('sys.stderr'), self.assertRaises(SystemExit):
                main()

    def test_legal_finish_and_winner_orientation(self):
        pts, score = compact_points('8,-0,10,5', 1)
        self.assertEqual(score, (1, 3))
        self.assertEqual(pts, [(8,11),(11,0),(10,12),(5,11)])
        self.assertFalse(valid_games(pts+[(11,2)], (2,3), 3))
        self.assertFalse(valid_games([(11,10)]*3, (3,0), 3))

    def test_bracket_final(self):
        body = """<ul class="koround"><li class="game winner">loadPlayer(24,7,10)</li>
        <li data-gameid="12" data-groupid="14"><div class="game-info">24-01-01 / 09:00</div></li>
        <li>loadPlayer(24,7,11)</li></ul><ul class="koround">
        <div class="tournamentWinner winner ko-position">loadPlayer(24,7,10)<span>&nbsp;5,8,7</span></div></ul>"""
        self.assertEqual(list(bracket(body)), [('12','14',('10','11'),0,'5,8,7',False,'24-01-01')])

    def test_missing_game_and_missing_group(self):
        a = self.audit
        body = """<table class="scheduleTable"><tr id="game-42"><td>1</td><td>25-10-01 / 10:00</td>
                  <td>1</td><td>A - B</td><td>11-6 11-2 12-10</td><td>3 - 0</td></tr></table>
                  <script>refreshScheduleTable(0)</script>"""
        a.groups = {'3':('7','1','groups'), '4':('7','1','groups')}
        a.players = {('7','1','1'):'httf-1', ('7','1','2'):'httf-2'}
        a.mappings['3'] = {'A':{'1'}, 'B':{'2'}}
        a.pages['.'] = [self.page('rounds_schedule2.php', {'group':'3'}, body)]
        a.schedules()
        self.assertEqual(a.ledger[0]['status'], 'unexplained_missing')
        self.assertEqual(a.notes[0]['reason'], 'missing_group_schedule')

    def test_equal_counts_do_not_hide_substitution(self):
        a = self.audit
        a.archive['ttscore-game-77'] = ('singles', dict(event_id='ttscore-7', source_id='key'))
        a.record('7','78','singles','key','scored',dict(player1_id='a'))
        a.pages['.'] = []
        a.teams()
        self.assertEqual(a.notes[0]['reason'], 'archive_only_singles')
        self.assertEqual(a.ledger[0]['status'], 'unexplained_missing')

    def test_unrelated_issue_does_not_hide_rubber_and_namespace(self):
        a = self.audit
        a.issues['7','42','9'].add('invalid_winner')
        a.archive['ttscore-game-42'] = ('fixture',dict(event_id='ttscore-7',source_id='key'))
        a.record('7','42','fixture','key','scored')
        a.record('7','42','singles','key','scored',dict(player1_id='a'),parent='42')
        self.assertEqual([x['status'] for x in a.ledger], ['matched','unexplained_missing'])

    def test_sheet_is_checked_despite_walkover(self):
        a = self.audit
        g = dict(ID='7', Home='11', Away='12', Winner='11', Countable='1', Score='3-0', Winsets='3')
        g.update({str(i)+'H':'11' for i in [1,2,3]})
        row = dict(team_games=g, homep_1=dict(AM='1',LastName='A'), awayp_1=dict(AM='2',LastName='B'))
        a.sheets['42'] = ('9','1','','2','2025-11-22',(0,4))
        a.record('9','42','fixture','k','scored',dict(date='2025-11-22'),detail='W.O')
        a.pages['.'] = [self.page('team_games.php', {'game':'42'}, json.dumps(dict(data=[row])))]
        a.teams()
        self.assertEqual(a.ledger[1]['status'], 'blocked_by_fixture')
        self.assertEqual(a.candidates()[0]['fixture_label'], 'W.O')
        g['Winner'] = '12'
        self.assertEqual(rubbers(row,'9')[1], 'invalid_winner')
        g.update(Winner='11',Home_2='44')
        self.assertEqual(rubbers(row,'9')[1], 'missing_identity')

    def test_mismatch_and_cutoff(self):
        a = self.audit
        a.archive['ttscore-game-5'] = ('singles',dict(event_id='ttscore-7',source_id='key',games='11:4'))
        a.record('7','5','singles','key','scored',dict(games='11:8'))
        a.record('7','6','singles','key','scored',dict(date='2026-12-14'))
        self.assertEqual(a.ledger[0]['detail'], 'games')
        self.assertEqual(a.ledger[1]['status'], 'after_cutoff')

    def test_ranking_latest_resolved_per_bundle(self):
        a = self.audit
        (a.base/'ranking-history').mkdir(parents=True)
        a.manifests['ranking-history'] = dict(coverage=dict(source_exceptions=[], unknown_clubs=[]))
        header = 'id,player_id,category,date,rank,points,club_id,source_id\n'
        for bundle, day in [('.', '2026-01-01'),('ranking-history','2026-02-01')]:
            selector = f'<select id="select-date"><option value="0">{day} Latest</option></select>'
            selector += '<select id="agecategoryid"><option value="2">Test</option></select>'
            data = '<tr><td>1</td><td></td><td>7</td><td>X</td><td></td><td></td><td></td><td>88</td></tr>'
            results = self.page('customer_ranking.php', {'agecategoryid':'2','select-date':'0'}, data)
            a.pages[bundle] = [self.page('customer_ranking.php', {}, selector), results]
            if bundle == '.':
                (a.base/'rankings.csv').write_text(header+f'httf-ranking-{day}-2-7,httf-7,Test,{day},1,88,,{results.key}\n')
        a.rankings()
        self.assertEqual(a.stats['ranking_exact'], 1)
        self.assertEqual(a.notes[0]['record'], 'httf-ranking-2026-02-01-2-7')
        self.assertEqual(a.notes[0]['reason'], 'missing_ranking')

    def test_standings_separate_rejection_from_omission(self):
        a = self.audit
        (a.base/'standings').mkdir(parents=True)
        (a.base/'standings'/'standings.csv').write_text('id\n')
        a.manifests['standings'] = dict(coverage=dict(standing_rejections=[]))
        data = '<div data-id="7"><table><tr><td>1</td><td>C - A</td><td>1</td><td>0</td><td>0</td><td>2</td></tr></table>'
        p = self.page('tournament_groups_league.php', {'event':'1','agecategoryid_league':'9'}, data)
        a.pages['standings'] = [p]
        a.standings()
        a.manifests['standings']['coverage']['standing_rejections'].append({'source_id':p.key})
        a.standings()
        self.assertEqual([x['reason'] for x in a.notes], ['missing_standing','rejected_standing'])


GROUP = '/rounds_schedule2.php?group=100&customer=24'
GROUPS = ('/rounds_schedule2.php', {'event': '1', **POST, 'agecategoryid_groups': '5'})
BRACKET = ('/tournament_ko_games.php', {'event': '1', **POST, 'agecategoryid_ko': '5', 'series': '1'})
FIXTURES = '/tournament_groups_league.php?group=88&customer=24'
SHEET = '/admin/ajax/team_games.php?game=201&customer=24'
STANDINGS = ('/tournament_groups_league.php', {'event': '777', **POST, 'agecategoryid_league': '5'})
RANKING_FORM = '/customer_ranking.php?customer=24'
RANKING = ('/customer_ranking.php', {**POST, 'select-date': '0', 'agecategoryid': '2'})
SEASON = ('/customer_events.php', {'customer': '24', 'season': '9', 'getStats': '1'})
EVERYTHING = ('/customer_events.php', {'customer': '24', 'season': '', 'getStats': '1'})


def without(*idents):
    return lambda rows: [row for row in rows if row['id'] not in idents]


def with_values(ident, **values):
    return lambda rows: [{**row, **values} if row['id'] == ident else row for row in rows]


def swap(old, new, count=1):
    def change(body):
        assert body.count(old) >= 1, f'{old!r} is not on the page'
        return body.replace(old, new, count)
    return change


class ReleaseAuditTests(unittest.TestCase):
    """The whole audit, as docs/OFFLINE_AUDIT.md runs it, on a release the real collector built. The untouched
    release gives nothing to report; each test changes one thing and must find that and nothing else."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.detailed = Release.build(Path(tmp.name)/'detailed')
        cls.compact = Release.build(Path(tmp.name)/'compact', compact=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.copies = Path(tmp.name), 0

    def copy(self, base=None):
        self.copies += 1
        return (base or self.detailed).copy(self.tmp/str(self.copies))

    def run_audit(self, release):
        self.out = release.root/'report'
        with patch.object(sys, 'argv', ['audit', '--imports', str(release.imports), '--capture', str(release.capture), '--out', str(self.out)]), \
                contextlib.redirect_stdout(io.StringIO()):
            main()

    def report(self, name):
        with (self.out/f'{name}.csv').open(encoding='utf-8', newline='') as source:
            return list(csv.DictReader(source))

    def found(self, *changes, base=None):
        """What the audit reports after the changes: the results that need a look, and the checks."""
        release = self.copy(base)
        for change in changes:
            change(release)
        self.run_audit(release)
        results = {row['id'].removeprefix('ttscore-'): ' '.join(filter(None, (row['status'], row['detail'])))
                   for row in self.report('ledger') if row['status'] not in ('matched', 'unplayed', 'bye')}
        return results, sorted((row['reason'], row['record'].removeprefix('ttscore-')) for row in self.report('checks'))

    def cases(self, *cases, base=None):
        for name, change, results, checks in cases:
            with self.subTest(name):
                self.assertEqual(self.found(*(change if isinstance(change, tuple) else (change,)), base=base), (results, sorted(checks)))

    def test_a_release_that_matches_its_pages_has_nothing_to_report(self):
        for base, ledger in ((self.detailed, {'singles': {'matched': 5, 'unplayed': 2}}),
                             (self.compact, {'singles': {'matched': 5, 'unplayed': 1}, 'slot': {'bye': 1}})):
            with self.subTest(base.root.name):
                self.assertEqual(self.found(base=base), ({}, []))
                summary = json.loads((self.out/'summary.json').read_text())
                self.assertEqual((summary['version'], summary['cutoff'], summary['checks']), ('9.9.9', DAY, {}))
                self.assertEqual(summary['ledger'], {'doubles': {'matched': 2}, 'fixture': {'matched': 1}, **ledger})
                counts = summary['counts']
                self.assertEqual((counts['ranking_exact'], counts['standing_exact'], counts['matrix_confirmed'], counts['review_candidates']), (4, 2, 2, 0))
                self.assertEqual([self.report(name) for name in ('candidates', 'review')], [[], []])
                self.assertEqual([(row['event'], row['deferred']) for row in self.report('zero_results')], [('3', '1')])

    def test_evidence_that_does_not_verify_stops_the_audit_before_any_comparison(self):
        def edited_table(release):
            with (release.imports/'matches.csv').open('a') as table:
                table.write('\n')

        def edited_page(release):
            (release.cache/(release.key(GROUP)+'.body')).write_text('edited')

        def lost_page(release):
            (release.cache/(release.key(*RANKING)+'.json')).unlink()

        def another_request(release):
            release.manifest(lambda m: m['requests'][release.key(GROUP)]['request'].update(url='https://app.ttscore.io/other'))
        for change, reasons in ((edited_table, {'csv_hash_mismatch'}), (edited_page, {'missing_or_corrupt_capture'}),
                                (lost_page, {'missing_or_corrupt_capture'}), (another_request, {'invalid_request'})):
            with self.subTest(change.__name__):
                release = self.copy()
                change(release)
                with self.assertRaisesRegex(SystemExit, 'Evidence verification failed.*No comparisons made'):
                    self.run_audit(release)
                self.assertEqual([path.name for path in self.out.iterdir()], ['evidence_errors.json'])
                self.assertEqual({row['reason'] for row in json.loads((self.out/'evidence_errors.json').read_text())}, reasons)

    def test_a_result_missing_from_the_archive_or_different_there_is_found(self):
        self.cases(
            ('a missing single', lambda r: r.table('matches.csv', without('ttscore-game-10')), {'game-10': 'unexplained_missing'}, []),
            ('a missing double', lambda r: r.table('doubles.csv', without('ttscore-game-30')), {'game-30': 'unexplained_missing'}, []),
            ('another score', lambda r: r.table('matches.csv', with_values('ttscore-game-10', games='11:5|11:5|11:6')), {'game-10': 'mismatch games'}, []),
            ('sides swapped', lambda r: r.table('matches.csv', with_values('ttscore-game-10', player1_id='httf-112', player2_id='httf-111')),
             {'game-10': 'mismatch player1_id,player2_id'}, []),
            ('another winner of a double', lambda r: r.table('doubles.csv', with_values('ttscore-game-30', winner_side='2')), {'game-30': 'mismatch winner_side'}, []),
            ('another page cited', lambda r: r.table('matches.csv', with_values('ttscore-game-10', source_id='elsewhere')), {'game-10': 'mismatch source_id'}, []),
            ('a fixture score', lambda r: r.table('fixtures.csv', with_values('ttscore-game-201', home_score='3')), {'game-201': 'mismatch home_score'}, []),
            ('a result no page shows', lambda r: r.table('matches.csv', lambda rows: rows+[{**rows[0], 'id': 'ttscore-game-999'}]),
             {}, [('archive_only_singles', 'game-999')]),
            ('a result held twice', lambda r: r.table('matches.csv', lambda rows: rows+[r for r in rows if r['id'] == 'ttscore-game-10']),
             {}, [('duplicate_archive_id', 'game-10')]))

    def test_a_missing_result_read_from_the_bracket_alone_is_found(self):
        self.cases(('the final', lambda r: r.table('matches.csv', without('ttscore-game-22')), {'game-22': 'unexplained_missing'}, []),
                   ('its score', lambda r: r.page(BRACKET[0], swap('-8,7,9,6', '-8,7,9,5'), BRACKET[1]), {'game-22': 'mismatch games'}, []),
                   ('an unreadable score', lambda r: r.page(BRACKET[0], swap('-8,7,9,6', '-8,7,9'), BRACKET[1]), {'game-22': 'mismatch invalid_compact'}, []),
                   ('no score', lambda r: r.page(BRACKET[0], swap('<span>-8,7,9,6</span>', ''), BRACKET[1]), {'game-22': 'mismatch unverified_bracket'}, []),
                   ('a bye with a score', lambda r: r.page(BRACKET[0], swap('loadPlayer(24,1,3)">P</a></div></li></ul><ul class="koround">',
                                                                             'loadPlayer(24,1,3)">P</a></div></li></ul><ul class="koround">'
                                                                             '<div class="ko-position">loadPlayer(24,1,3)<span>5,5,5</span></div>'), BRACKET[1]),
                    {'game-21': 'bye_with_score'}, []),
                   base=self.compact)

    def test_what_is_missing_is_listed_for_a_person_with_the_evidence_to_look_at(self):
        self.found(lambda r: r.table('matches.csv', without('ttscore-game-10')))
        single, = self.report('candidates')
        self.assertEqual({key: single[key] for key in ('event', 'season', 'date', 'kind', 'status', 'score', 'games', 'same_players_same_day')},
                         {'event': '1', 'season': '2025-26', 'date': '2025-11-08', 'kind': 'singles', 'status': 'unexplained_missing',
                          'score': '3-0', 'games': '11:5|11:5|11:5', 'same_players_same_day': ''})
        self.assertEqual((single['source'], single['schedule']), (self.detailed.key(GROUP),)*2)
        # The whole fixture is gone: its rubbers are held back by the parent, and the sheet is named beside the schedule.
        self.assertEqual(self.found(lambda r: r.table('fixtures.csv', lambda rows: []), lambda r: r.table('doubles.csv', without('ttscore-team-game-2')),
                                    lambda r: r.table('matches.csv', without('ttscore-team-game-1'))),
                         ({'game-201': 'unexplained_missing', 'team-game-1': 'blocked_by_fixture', 'team-game-2': 'blocked_by_fixture'}, []))
        fixture, first, second = self.report('candidates')
        self.assertEqual((fixture['kind'], fixture['score'], fixture['same_players_same_day']), ('fixture', '2-0', 'unverified'))
        self.assertEqual([(row['kind'], row['fixture'], row['fixture_score']) for row in (first, second)], [('singles', '201', '2-0'), ('doubles', '201', '2-0')])
        self.assertEqual((first['source'], first['schedule']), (self.detailed.key(SHEET), self.detailed.key(FIXTURES)))
        self.assertEqual(len(self.report('review')), 3)

    def test_the_same_pair_on_the_same_day_under_another_id_is_pointed_out(self):
        self.found(lambda r: r.table('matches.csv', with_values('ttscore-game-10', id='ttscore-game-998')))
        self.assertEqual(self.report('candidates')[0]['same_players_same_day'], 'ttscore-game-998')

    def test_an_exclusion_the_archive_documents_is_told_from_an_omission(self):
        def issue(reason, **where):
            return lambda r: r.manifest(lambda m: m['coverage']['issues'].append({'event': '777', 'game': '201', 'reason': reason, **where}))
        no_link = lambda r: r.table('matches.csv', with_values('ttscore-team-game-1', fixture_id=''))  # noqa: E731
        gone = lambda r: r.table('matches.csv', without('ttscore-team-game-1'))  # noqa: E731
        self.cases(('documented', (gone, issue('invalid_score', row='1')), {'team-game-1': 'documented_exclusion'}, []),
                   ('documented for another row', (gone, issue('invalid_score', row='2')), {'team-game-1': 'unexplained_missing'}, []),
                   ('unlinked for a reason', (no_link, issue('fixture_club_labels_do_not_distinguish_teams')), {'team-game-1': 'known_unlinked'}, []),
                   ('unlinked without one', no_link, {'team-game-1': 'mismatch fixture_id'}, []))
        self.found(gone, issue('invalid_score', row='1'))
        self.assertEqual([row['reasons'] for row in self.report('review')], ['invalid_score'])

    def test_a_reviewed_single_without_its_fixture_is_accepted_only_as_reviewed(self):
        def reviewed(kept=True, sha=None):
            def change(release):
                key = release.key(SHEET)
                review = {'201': {'event': '777', 'matches': ['ttscore-team-game-1'], 'sheet': key,
                                  'sheet_sha256': sha or json.loads((release.cache/f'{key}.json').read_text())['sha256']}}
                release.table('fixtures.csv', lambda rows: [])
                release.table('doubles.csv', without('ttscore-team-game-2'))
                release.table('matches.csv', with_values('ttscore-team-game-1', fixture_id=''))
                release.manifest(lambda m: m['coverage']['issues'].append({'event': '777', 'game': '201', 'reason': 'fixture_winner_disagrees'}))
                release.manifest(lambda m: m['coverage'].update(reviewed_team_singles=review))
                (release.imports.parent/'data').mkdir()
                (release.imports.parent/'data'/'reviewed-team-singles.json').write_text(json.dumps(review if kept else {}))
            return change
        rest = {'game-201': 'documented_exclusion', 'team-game-2': 'blocked_by_fixture'}
        self.cases(('as reviewed', reviewed(), {**rest, 'team-game-1': 'reviewed_unlinked'}, []),
                   ('the sheet has changed since', reviewed(sha='0'*64), {**rest, 'team-game-1': 'mismatch fixture_id'}, []),
                   ('not in the review file', reviewed(kept=False), {**rest, 'team-game-1': 'mismatch fixture_id'}, [('review_scope_mismatch', '')]))

    def test_a_reviewed_day_is_used_only_where_the_row_shows_none_and_the_rest_is_still_checked(self):
        def reviewed(day='2025-11-08', kept=True, shown='00-00-00'):
            def change(release):
                review = {'reviewed': DAY, 'events': {'1': {'basis': 'listing', 'days': [{'date': day, 'category': 'Men', 'games': ['10']}]}}}
                release.page(GROUP, swap('25-11-08', shown))
                release.manifest(lambda m: m['coverage'].update(reviewed_dates=review))
                (release.imports.parent/'data').mkdir()
                (release.imports.parent/'data'/'reviewed-dates.json').write_text(json.dumps(review if kept else {}))
            return change
        self.cases(('as reviewed', reviewed(), {}, []),
                   ('another day than the archive holds', reviewed('2025-11-09'), {'game-10': 'mismatch date'}, []),
                   ('the row shows a day of its own', reviewed(shown='25-11-07'), {'game-10': 'mismatch date'}, []),
                   ('another score', (reviewed(), lambda r: r.table('matches.csv', with_values('ttscore-game-10', games='11:5|11:5|11:6'))), {'game-10': 'mismatch games'}, []),
                   ('not in the review file', reviewed(kept=False), {'game-10': 'mismatch invalid_date'}, [('matrix_pair_unconfirmed', '100'), ('review_scope_mismatch', '')]))

    def test_a_result_after_the_cutoff_is_not_an_omission(self):
        ended = lambda r: r.manifest(lambda m: m['coverage']['events']['1'].update(snapshot_date='2025-11-08'))  # noqa: E731
        gone = lambda r: r.table('matches.csv', without('ttscore-game-10', 'ttscore-game-20'))  # noqa: E731
        self.assertEqual(self.found(gone, ended)[0], {'game-10': 'unexplained_missing', 'game-20': 'after_cutoff'})

    def test_a_schedule_row_that_is_not_a_clear_result_never_counts_as_one(self):
        row = '<td>25-11-08 / 10:00</td><td>1</td><td>Testopoulos A. - Test B.</td><td>11-5 11-5 11-5</td><td>3-0</td>'
        for name, new, state in (
                ('walkover', row.replace('11-5 11-5 11-5', 'W.O'), 'walkover'), ('no total', row.replace('3-0', '0-0'), 'points_without_total'),
                ('level', row.replace('3-0', '3-3'), 'unclear_total'), ('words', row.replace('3-0', 'won'), 'unclear_total'),
                ('no date', row.replace('25-11-08', '00-00-00'), 'invalid_date'), ('too few points', row.replace('11-5 11-5 11-5', '11-5 11-5'), 'invalid_points'),
                ('unfinished game', row.replace('11-5 11-5 11-5', '11-5 11-5 10-5'), 'invalid_points'), ('unplayed', row.replace('11-5 11-5 11-5', '').replace('3-0', ''), 'unplayed')):
            with self.subTest(name):
                results, _ = self.found(lambda r: r.page(GROUP, swap(row, new)))
                self.assertRegex(results.get('game-10', 'matched'), f'^mismatch (date,)?{state}$')

    def test_pages_the_audit_cannot_read_are_reported_not_skipped(self):
        everything = [('archive_only_singles', 'game-10'), ('archive_only_singles', 'game-11')]
        self.cases(('unknown discipline', lambda r: r.page(GROUP, swap('Table(0)', 'Table(7)')), {}, [('unknown_schedule', '100'), *everything]),
                   ('a row with a missing cell', lambda r: r.page(GROUP, swap('<td>1</td><td>25-11-08', '<td>25-11-08')), {},
                    [('unreadable_schedule_row', '100'), ('archive_only_singles', 'game-10'), ('matrix_pair_unconfirmed', '100')]),
                   ('a schedule nothing links to', lambda r: r.add_page('/rounds_schedule2.php?group=555&customer=24', 'x'), {}, [('unlinked_schedule', '555')]),
                   ('a schedule never read', lambda r: r.forget_page(GROUP), {}, [('missing_group_schedule', '100'), *everything]))

    def test_the_group_table_confirms_each_result_and_tells_apart_a_shared_short_name(self):
        page = lambda old, new: lambda r: r.page(GROUPS[0], swap(old, new), GROUPS[1])  # noqa: E731
        table_pair = [('matrix_pair_unconfirmed', '100')]
        self.cases(('another total', page('<td class="vs">3-0</td>', '<td class="vs">3-1</td>'), {}, [('matrix_difference', '10')]),
                   ('a walkover', page('<td class="vs">3-0</td>', '<td class="vs">W.O</td>'), {}, [('matrix_walkover_with_points', '10')]),
                   ('a pair not scheduled', page('<td class="vs"></td></tr><tr><td><a onclick="loadPlayer(24,1,3', '<td class="vs">3-2</td></tr><tr><td><a onclick="loadPlayer(24,1,3'),
                    {}, table_pair))
        shared = (page('>Test E.<', '>Test B.<'), lambda r: r.page(GROUP, swap('Testopoulos A. - Test E.', 'Testopoulos A. - Test B.')))
        self.assertEqual(self.found(*shared), ({}, []), 'two athletes called Test B.: the totals 3-0 and 3-1 say which game is whose')
        results, checks = self.found(*shared, page('<td class="vs">3-1</td>', '<td class="vs">3-0</td>'), page('<td class="vs">3-0</td><td class="vs">3-0</td>', '<td class="vs">3-2</td><td class="vs">3-2</td>'))
        self.assertEqual(results, {})
        self.assertEqual([check for check in checks if check[0] == 'identity_unverified'], [('identity_unverified', '10'), ('identity_unverified', '11')])

    def test_a_missing_result_without_a_known_player_is_marked_so(self):
        self.assertEqual(self.found(lambda r: r.page(GROUP, swap('Testopoulos A. - Test B.', 'Somebody Else - Test B.')),
                                    lambda r: r.table('matches.csv', without('ttscore-game-10'))),
                         ({'game-10': 'scored_without_identity'}, [('identity_unverified', '10'), ('matrix_pair_unconfirmed', '100')]))

    def test_differences_between_the_listing_the_archive_and_the_views_read_are_found(self):
        select = '/rounds_schedule2.php?event=1&customer=24'
        everything = '/customer/24/event/1'
        card = '<a href="https://app.ttscore.io/customer/24/event/9"><h4>N</h4></a></div>'
        self.cases(
            ('an event not held', lambda r: r.table('events.csv', without('ttscore-3')), {}, [('catalog_difference', '')]),
            ('an event of an earlier account', lambda r: r.table('events.csv', lambda rows: rows+[
                {**rows[0], 'id': 'ttscore-50', 'season': '2016-17', 'source_status': 'listed_by_earlier_account'}]), {},
             [('uncached_event_navigation', '')]),
            ('an event held twice', lambda r: r.table('events.csv', lambda rows: rows+[rows[0]]), {}, [('duplicate_event', '')]),
            ('another season', lambda r: r.table('events.csv', with_values('ttscore-1', season='2024-25')), {}, [('season_difference', '')]),
            ('an event listed twice', lambda r: r.page(SEASON[0], swap('</div>', card.replace('/9', '/3')), SEASON[1]), {},
             [('duplicate_event_listing', ''), ('duplicate_season', '')]),
            ('an event without a season', lambda r: r.page(EVERYTHING[0], swap('</div>', card), EVERYTHING[1]), {},
             [('catalog_difference', ''), ('uncached_event_navigation', '')]),
            ('a season never read', lambda r: r.page('/customer_events.php?customer=24', swap('</select>', '<option value="8">2024-25</option></select>')), {},
             [('incomplete_catalog', '')]),
            ('a category never read', lambda r: r.page(select, swap('</select>', '<option value="7">Women</option></select>')), {}, [('category_not_cached', '')]),
            ('a category no longer offered', lambda r: r.add_page('/rounds_schedule2.php', '', {'event': '1', **POST, 'agecategoryid_groups': '7'}), {},
             [('unexpected_category', ''), ('blank_view', '7')]),
            ('a view never read', lambda r: r.page(everything, lambda body: body+'<a href="/tournament_ko_games.php?event=1&series=2">x</a>'), {}, [('uncached_selector', '')]),
            ('an event page never read', lambda r: r.forget_page(everything), {}, [('uncached_event_navigation', '')]))

    def test_overview_pages_are_followed_and_what_cannot_be_placed_is_reported(self):
        def following(cited=True):
            def change(release):
                url = '/rounds_schedule2.php?tournament=1&customer=24&page=2'
                release.page(GROUPS[0], lambda body: body+f"<a onclick=\"nextPage('https://app.ttscore.io{url}')\">2</a>", GROUPS[1])
                if cited:
                    release.add_page(url, '<button onclick="loadSchedule(\'101\')">Results</button>')
            return change
        for name, change, wanted in (
                ('a second page with a group', following(), [('missing_group_schedule', '101')]),
                ('a second page never read', following(cited=False), [('missing_next_page', '')]),
                ('a page nothing leads to', lambda r: r.add_page('/rounds_schedule2.php?tournament=1&customer=24&page=9', ''), [('unlinked_page', '')]),
                ('a view without a group', lambda r: r.add_page('/rounds_schedule2.php', '<p>soon</p>', {'event': '1', **POST, 'agecategoryid_groups': '7'}),
                 [('no_groups_in_view', '7'), ('unexpected_category', '')]),
                ('an unknown series', lambda r: r.add_page('/tournament_ko_games.php', '', {'event': '1', **POST, 'agecategoryid_ko': '5', 'series': '4'}),
                 [('unexpected_category', ''), ('unknown_phase', '')])):
            with self.subTest(name):
                self.assertEqual(self.found(change), ({}, wanted))
        _, checks = self.found(lambda r: r.page(GROUPS[0], swap("loadSchedule('200')", "loadSchedule('100')"), {**GROUPS[1], 'agecategoryid_groups': '6'}))
        self.assertIn(('ambiguous_group', '100'), checks)

    def test_one_game_or_list_given_twice_is_reported(self):
        roster = ('/tournament_players.php', {'event': '1', **POST, 'agecategoryid_players': '5'})
        final = '/rounds_schedule2.php?group=302&customer=24'
        self.cases(('one id for two results', lambda r: r.page(final, swap('game-22', 'game-10')), {'game-22': 'mismatch source_id'},
                    [('conflicting_source_id', 'game-10'), ('identity_unverified', '10')]),
                   ('one id twice in the bracket', lambda r: r.page(BRACKET[0], swap('data-gameid="21"', 'data-gameid="20"'), BRACKET[1]), {}, [('duplicate_bracket_id', '20'), ('identity_unverified', '20')]),
                   ('an id outside the rounds', lambda r: r.page(BRACKET[0], lambda body: body+'<i data-gameid="77"></i>', BRACKET[1]), {}, [('unparsed_bracket_id', '77')]),
                   ('a participant of another event', lambda r: r.page(roster[0], lambda body: body.replace('"EventID": 1', '"EventID": 2', 1), roster[1]), {},
                    [('wrong_participant_event', '')]),
                   ('an event page without a view', (lambda r: r.add_page('/customer/24/event/3', '<h1>Undated</h1>'),
                                                     lambda r: r.manifest(lambda m: m['coverage']['batch'].update(deferred=[]))), {}, [('no_supported_view', '')]))
        both = f'<option value="8">{LATEST}</option></select>'
        _, checks = self.found(lambda r: r.page(RANKING_FORM, lambda body: body[:-len('</select>')]+both),
                               lambda r: r.add_page(RANKING[0], (r.cache/(r.key(*RANKING)+'.body')).read_text(), {**RANKING[1], 'select-date': '8'}))
        self.assertIn(('duplicate_snapshot', f'2/{LATEST}'), checks)

    def test_a_team_sheet_is_read_against_its_fixture(self):
        def sheet(**values):
            def change(body):
                data = json.loads(body)
                data['data'][0]['team_games'].update(values)
                return json.dumps(data)
            return lambda r: r.page(SHEET, change)
        self.cases(('an unfinished rubber', sheet(Score='1-0', Winner='-1'), {'team-game-1': 'mismatch incomplete'}, [('sheet_valid_scores_differ', '201')]),
                   ('one that does not count', sheet(Countable='0'), {'team-game-1': 'mismatch noncountable'}, [('sheet_valid_scores_differ', '201')]),
                   ('an unused line', sheet(Score='', Winner='', **{f'{n}{s}': '0' for n in range(1, 8) for s in 'HA'}), {'team-game-1': 'mismatch unused'},
                    [('sheet_valid_scores_differ', '201')]),
                   ('never read', lambda r: r.forget_page(SHEET), {}, [('missing_sheet', '201'), ('archive_only_singles', 'team-game-1'), ('archive_only_doubles', 'team-game-2')]),
                   ('of no known fixture', lambda r: r.add_page('/admin/ajax/team_games.php?game=5&customer=24', '{"data": [{}]}'), {}, [('unlinked_sheet', '5')]),
                   ('empty, of no known fixture', lambda r: r.add_page('/admin/ajax/team_games.php?game=5&customer=24', '{"data": []}'), {}, []),
                   ('a walkover the archive counts', lambda r: r.page(FIXTURES, swap('<td></td><td>2-0', '<td>W.O</td><td>2-0')), {}, [('archived_walkover_label', 'game-201')]))
        self.assertEqual(self.found(lambda r: r.page(FIXTURES, swap('<td></td><td>2-0', '<td>W.O</td><td>2-0')), lambda r: r.table('fixtures.csv', lambda rows: []))[0],
                         {'game-201': 'walkover W.O'})

    def test_pages_kept_but_not_cited_only_point_at_ids(self):
        day = '/event_schedule.php?event=1&date=2025-11-08&customer=24'
        body = json.dumps({'data': [{'games': {'ID': '10'}}, {'games': {'ID': '4040'}}]})
        self.assertEqual(self.found(lambda r: r.add_page(day, body, bundle=None)), ({}, [('extra_schedule_id', '4040')]))

        def damaged(release):
            (release.cache/(release.add_page(day, body, bundle=None)+'.body')).write_text('cut')
        self.assertEqual(self.found(damaged), ({}, [('unverified_extra_capture', '')]))

    def test_every_ranking_row_is_compared_with_the_published_list(self):
        first, second = f'httf-ranking-{LATEST}-2-111', f'httf-ranking-{LATEST}-2-112'
        line = '<tr><td>1</td><td></td><td>111</td><td>Testopoulos A</td><td>Club A</td><td></td><td></td><td>90</td></tr>'
        page = lambda old, new: lambda r: r.page(RANKING[0], swap(old, new), RANKING[1])  # noqa: E731
        self.cases(
            ('a missing row', lambda r: r.table('rankings.csv', without(first)), {}, [('missing_ranking', first)]),
            ('an invented row', lambda r: r.table('rankings.csv', lambda rows: rows+[{**rows[0], 'id': 'invented'}]), {}, [('archive_only_ranking', 'invented')]),
            ('a row held twice', lambda r: r.table('rankings.csv', lambda rows: rows+rows[:1]), {}, [('duplicate_ranking', first)]),
            ('other points', lambda r: r.table('rankings.csv', with_values(second, points='1')), {}, [('ranking_mismatch', second)]),
            ('a row listed twice', page(line, line*2), {}, [('duplicate_source_ranking', first)]),
            ('a row of another shape', page(line, line.replace('<td></td>', '', 1)), {}, [('malformed_ranking', ''), ('archive_only_ranking', first)]),
            ('an empty list', lambda r: r.page(RANKING[0], lambda body: '<p>none</p>', RANKING[1]), {},
             [('empty_ranking', ''), ('archive_only_ranking', first), ('archive_only_ranking', second)]),
            ('a list never read', lambda r: r.forget_page(*RANKING), {},
             [('missing_snapshot', f'2/{LATEST}'), ('archive_only_ranking', first), ('archive_only_ranking', second)]),
            ('no list of dates', lambda r: r.forget_page(RANKING_FORM, bundle='ranking-history'), {},
             [('ranking_selector_missing', ''), ('missing_snapshot', f'2/{OLDER}'), ('archive_only_ranking', f'httf-ranking-{OLDER}-2-111'), ('archive_only_ranking', f'httf-ranking-{OLDER}-2-112')]))
        self.found(lambda r: r.table('rankings.csv', with_values(second, points='1', rank='9')))
        self.assertEqual([row['detail'] for row in self.report('checks')], ['rank,points'], 'the fields that differ are named')

    def test_a_ranking_club_may_differ_only_where_the_archive_says_why(self):
        ident, other = f'httf-ranking-{OLDER}-2-111', 'club-name-other'
        club = lambda value: lambda r: r.table('rankings-2026.csv', with_values(ident, club_id=value), 'ranking-history')  # noqa: E731
        allow = lambda **cover: lambda r: r.manifest(lambda m: m['coverage'].update(cover), 'ranking-history')  # noqa: E731
        self.cases(('unexplained', club(other), {}, [('ranking_mismatch', ident)]),
                   ('a recorded exception', (club(other), allow(source_exceptions=[{'row': ident, 'source_club': 'Club A', 'published_club_id': other}])), {}, []),
                   ('a club of no known name', (club(''), allow(unknown_clubs=[{'category': 'Men', 'date': OLDER, 'club': 'Club A'}])), {}, []),
                   ('unknown on another date', (club(''), allow(unknown_clubs=[{'category': 'Men', 'date': LATEST, 'club': 'Club A'}])), {}, [('ranking_mismatch', ident)]))

    def test_every_line_of_a_league_table_is_compared(self):
        first, second = 'standing-88-1', 'standing-88-2'
        page = lambda change: lambda r: r.page(STANDINGS[0], change, STANDINGS[1])  # noqa: E731
        table = lambda change: lambda r: r.table('standings.csv', change, 'standings')  # noqa: E731
        line = '<tr class="pos-2">'
        self.cases(
            ('a missing line', table(without('ttscore-'+first)), {}, [('missing_standing', first)]),
            ('an invented line', table(lambda rows: rows+[{**rows[0], 'id': 'invented'}]), {}, [('archive_only_standing', 'invented')]),
            ('a line held twice', table(lambda rows: rows+rows[:1]), {}, [('duplicate_standing', first)]),
            ('other points', table(with_values('ttscore-'+second, points='7')), {}, [('standing_mismatch', second)]),
            ('another club', table(with_values('ttscore-'+second, club_name='Club C')), {}, [('standing_mismatch', second)]),
            ('an empty place', page(swap(line, '<tr><td>3</td><td>x - BYE</td><td>0</td><td>0</td><td>0</td><td>0</td></tr>'+line)), {}, []),
            ('a line of another shape', page(swap(line, '<tr><td>3</td><td>x</td></tr>'+line)), {}, [('malformed_standing', '88')]),
            ('a place listed twice', page(swap('<td class="">2</td>', '<td class="">1</td>')), {},
             [('duplicate_source_standing', first), ('missing_standing', first), ('archive_only_standing', second)]),
            ('no table', page(swap('data-id="88"', '')), {}, [('no_standing_table', ''), ('archive_only_standing', first), ('archive_only_standing', second)]))


class PageReadingTests(unittest.TestCase):
    def test_a_selector_or_bracket_of_another_shape_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'missing_selector'):
            options('<select id="other"></select>', 'agecategoryid')
        game = '<li data-gameid="1" data-groupid="2"></li>'
        for body in (f'<ul class="koround">{game}<li></li></ul>', f'<ul class="koround"><li></li>{game}</ul>',
                     '<ul class="koround"><li></li><li data-gameid="1"></li><li></li></ul>'):
            with self.assertRaisesRegex(ValueError, 'invalid_bracket'):
                list(bracket(body))

    def test_a_bracket_score_no_match_can_end_on_is_refused(self):
        for tokens in ('5,5', '5,5,5,5,5', '-5,-5,-5', '5,-5,5'):
            with self.subTest(tokens), self.assertRaisesRegex(ValueError, 'invalid_bracket_score'):
                compact_points(tokens, 0)


class IndividualLeagueTests(unittest.TestCase):
    """A round robin recovered from the daily schedule (events 506 and 510): the audit works out who played by itself."""

    def league(self, registered, **changes):
        """Two games of a synthetic event 7. changes edit the parts by name before the pages are written."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        numbers = {'11': '901', '12': '902', '13': '903'} if registered else dict.fromkeys(('11', '12', '13'), '')
        names = {'11': 'ALPHA', '12': 'BETA', '13': 'GAMMA'}
        pids = {i: 'httf-'+numbers[i] if registered else 'ttscore-local-7-'+i for i in names}
        people = {i: {'ID': i, 'EventID': '7', 'CategoryID': '1', 'Team': 0, 'AM': numbers[i], 'LastName': names[i], 'FirstName': 'X'} for i in names}
        part = {'roster': list(people.values()),
                'day': [{'games': {'ID': game, 'Date': '2022-05-21', 'Time': '10:00', 'Table': '1'}, 'homep': dict(people[a]), 'awayp': dict(people[b])}
                        for game, a, b in (('41', '11', '12'), ('42', '13', '11'))],
                'cells': [['41', '22-05-21 / 10:00', 'ALPHA X. - BETA X.', '3 - 0'], ['42', '22-05-21 / 10:00', 'GAMMA X. - ALPHA X.', '3 - 0'],
                          ['43', '22-05-21 / 10:00', 'BETA X. - GAMMA X.', '3 - 0']],
                'stored': [{'id': pids[i], 'name': names[i]+' X', 'aliases': '', 'identity_basis': 'federation_registration' if registered else 'event_local',
                            'source_id': 'roster'} for i in names],
                'spec': {'group': '3', 'category': '1', 'date': '2022-05-21', 'matches': ['41', '42'], 'players': sorted(pids.values()),
                         **({'identity': 'federation_registration'} if registered else {})},
                'url': 'https://app.ttscore.io/event_schedule.php?event=7&date=2022-05-21'}
        for name, change in changes.items():
            change(part[name])
        audit = Audit(root/'imports', root/'capture')
        audit.cutoff, audit.cutoffs, audit.deferred = '2026-12-13', {}, set()
        audit.groups, audit.categories = {'3': ('7', '1', '')}, {('7', '1'): 'Men'}
        audit.players = {('7', '1', i): pids[i] for i in names}
        rows = ''.join(f'<tr id="game-{game}"><td>1</td><td>{when}</td><td>1</td><td>{who}</td><td>11-1 11-2 11-3</td><td>{score}</td></tr>'
                       for game, when, who, score in part['cells'])

        def page(key, endpoint, args, body):
            (root/key).write_text(body)
            return Page(key, endpoint, args, root/key, digest(body.encode()))
        audit.pages['.'] = [
            page('schedule', 'tournament_groups_league.php', {'group': '3'}, f'<script>refreshScheduleTable(0)</script><table id="scheduleTable">{rows}</table>'),
            page('roster', 'tournament_players.php', {'event': '7', 'agecategoryid_players': '1'}, json.dumps(part['roster'])),
            page('day', 'event_schedule.php', {'date': '2022-05-21'}, json.dumps({'data': part['day']}))]
        spec = {'schedule': 'schedule', 'roster': 'roster', 'day': 'day', 'evidence': {p.key: p.sha for p in audit.pages['.']}, **part['spec']}
        audit.manifests['.'] = {'coverage': {'reviewed_individual_leagues': {'7': spec}}, 'requests': {'day': {'request': {'url': part['url']}}}}
        audit.base.mkdir()
        with (audit.base/'players.csv').open('w', newline='') as target:
            writer = csv.DictWriter(target, fieldnames=list(part['stored'][0]))
            writer.writeheader()
            writer.writerows(part['stored'])
        return audit, pids

    def test_each_reviewed_game_is_bound_to_the_athletes_of_that_day(self):
        for registered in (True, False):
            with self.subTest(registered=registered):
                audit, pids = self.league(registered)
                audit.schedules()
                played = {ident: fields for ident, (_, _, fields) in audit.seen.items()}
                self.assertEqual((played['ttscore-game-41']['player1_id'], played['ttscore-game-41']['player2_id']), (pids['11'], pids['12']))
                self.assertEqual((played['ttscore-game-42']['player1_id'], played['ttscore-game-42']['winner_id']), (pids['13'],)*2)
                self.assertEqual(played['ttscore-game-41']['phase'], 'groups')
                self.assertNotIn('player1_id', played['ttscore-game-43'], 'a game outside the review is not given names')

    def test_another_event_or_group_is_left_to_the_ordinary_reading(self):
        audit, _ = self.league(True)
        self.assertEqual(audit.individual_league('8', '1', '3', audit.pages['.'][0]), {})
        self.assertEqual(audit.individual_league('7', '1', '4', audit.pages['.'][0]), {})

    def test_anything_that_no_longer_fits_the_review_stops_the_audit(self):
        def first(**values):
            return lambda rows: rows[0].update(values)
        for registered, changes, said in (
                (True, {'spec': lambda s: s.update(category='2')}, 'league_sources'), (True, {'spec': lambda s: s.update(date='2022-05-22')}, 'league_sources'),
                (True, {'spec': lambda s: s.update(evidence={'day': 'x'})}, 'changed_league_evidence'),
                (True, {'day': lambda d: d[0]['games'].update(Table='9')}, 'daily_schedule'), (True, {'day': lambda d: d[0]['games'].update(Time='11:00')}, 'daily_schedule'),
                (True, {'day': lambda d: d[0].update(awayp=d[0]['homep'])}, 'daily_schedule'),
                (True, {'day': lambda d: d[0]['homep'].update(AM='999')}, 'registered_identity'), (True, {'stored': first(name='DELTA X')}, 'registered_identity'),
                (True, {'stored': first(identity_basis='event_local')}, 'registered_identity'),
                (False, {'stored': first(source_id='another page')}, 'local_identity'), (False, {'stored': first(name='DELTA X')}, 'local_identity'),
                (False, {'cells': lambda c: c[0].__setitem__(2, 'OMEGA X. - BETA X.')}, 'local_identity'),
                (True, {'spec': lambda s: s.update(matches=['41', '42', '49'])}, 'league_scope'), (True, {'spec': lambda s: s['players'].pop()}, 'league_scope')):
            with self.subTest(said=said, registered=registered), self.assertRaisesRegex(ValueError, said):
                audit, _ = self.league(registered, **changes)
                audit.schedules()
