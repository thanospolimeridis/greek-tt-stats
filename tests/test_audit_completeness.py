"""Offline completeness checks on synthetic source pages only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from audit_completeness import Audit, Cache, Page, bracket, compact_points, digest, main, rubbers, valid_games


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
