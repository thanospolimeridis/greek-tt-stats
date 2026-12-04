import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))  # test_ttscore, also when run as tests.test_historical
import historical
from historical import History, game_score, ko_groups, team_double
from import_csv import DataError
from ttscore import BASE, Client, Importer, SourceAccessError, digest
import test_ttscore


def no_network(case):
    """For the rest of the test, anything that would leave the machine or wait for it fails instead."""
    for target in ('urllib.request.OpenerDirector.open','urllib.request.urlopen','time.sleep'):
        guard=patch(target,side_effect=AssertionError(target+' reached by an offline test'))
        guard.start();case.addCleanup(guard.stop)


def request_key(path,form=None):
    request={'url':BASE+path,'method':'POST' if form is not None else 'GET','form':form}
    return digest(json.dumps(request,sort_keys=True).encode()),request


def store(cache,path,body,form=None):
    """Write one response the way the collector's client caches it."""
    (key,request),data=request_key(path,form),body.encode()
    cache.mkdir(parents=True,exist_ok=True)
    (cache/f'{key}.body').write_bytes(data)
    (cache/f'{key}.json').write_text(json.dumps({'request':request,'retrieved_at':'2026-11-20T07:00:00+00:00',
                                                 'sha256':digest(data),'bytes':len(data),'status':200}))


def forget(cache,path,form=None):
    """Remove one cached response, as if it had never been retrieved."""
    key,_=request_key(path,form)
    for suffix in ('body','json'):(cache/f'{key}.{suffix}').unlink()


def schedule(discipline,*games):
    """A results table; each game is (game, 'yy-mm-dd', participants, game scores, final score)."""
    rows=''.join(f'<tr id="game-{game}"><td>1</td><td>{day} / 10:00</td><td>1</td><td>{names}</td><td>{points}</td><td>{score}</td></tr>'
                 for game,day,names,points,score in games)
    return f'<script>refreshScheduleTable({discipline})</script><table id="scheduleTable">{rows}</table>'


def rows(folder,kind):
    with (folder/f'{kind}.csv').open(encoding='utf-8',newline='') as source:
        return {row['id']:row for row in csv.DictReader(source)}


class Source:
    """A synthetic TTScore, written into a cache folder as the collector would have cached it.

    The listing has a finished tournament (1), an entry without dates (3) and league 777.
    Tournament 1: a singles group of three with one game not played, a doubles group, and a
    bracket where A beats B, E has a bye, and A beats E in the final. League 777: one fixture
    with a singles and a doubles rubber. Athlete 111 is spelled differently in the two events.
    """
    GROUP=(('10','25-11-08','Testopoulos A. - Test B.','11-5 11-5 11-5','3-0'),
           ('11','25-11-08','Testopoulos A. - Test E.','11-5 5-11 11-5 11-5','3-1'),
           ('12','25-11-08','Test B. - Test E.','','0-0'))
    BRACKET={'300':('20','25-11-09','Testopoulos A. - Test B.','11-5 11-5 11-5','3-0'),
             '301':('21','25-11-09','BYE - Test E.','',''),
             '302':('22','25-11-09','Testopoulos A. - Test E.','8-11 11-7 11-9 11-6','3-1')}

    def __init__(self,cache):
        self.cache=cache
        events=[('1','Open','08/11/25-09/11/25'),('3','Undated','01/01/70-01/01/70'),('777','League','01/09/25-28/02/26')]
        grid='<div class="grid">'+''.join(f'<a href="{BASE}/customer/24/event/{ident}"><h4>{name}</h4><h6>{dates}</h6><h6>Hall</h6></a>'
                                          for ident,name,dates in events)+'</div>'
        self.put('/robots.txt','User-agent: *\nAllow: /\n')
        self.put('/customer/24','<a href="customer_events.php?customer=24">Events</a>')
        self.put('/customer_events.php?customer=24','<select name="select-season"><option value="">All</option><option value="9">2025-26</option></select>')
        for season in ('','9'):self.put('/customer_events.php',grid,{'customer':'24','season':season,'getStats':'1'})
        self.put('/customer/24/event/3','<h1>Undated</h1>')

    def put(self,path,body,form=None):
        store(self.cache,path,body,form)

    def tournament(self,details=True):
        """details: also the bracket's detail pages, which a compact reading never asks for."""
        links=[f'{BASE}/rounds_schedule2.php?event=1&customer=24',f'{BASE}/tournament_ko_games.php?event=1&customer=24&series=1']
        self.put('/customer/24/event/1',''.join(f"<a onclick=\"loadQueryResults('{link}')\">View</a>" for link in links))
        self.put('/rounds_schedule2.php?event=1&customer=24',
                 '<select name="agecategoryid_groups"><option value="5">Men</option><option value="6">Men Doubles</option></select>')
        self.put('/tournament_ko_games.php?event=1&customer=24&series=1','<select name="agecategoryid_ko"><option value="5">Men</option></select>')
        people=[{'ID':ident,'EventID':1,'Team':0,'AM':number,'LastName':last,'FirstName':first,'clubname':club,'Email':'private@example.org'}
                for ident,number,last,first,club in ((1,111,'Testopoulos','A','Club A'),(2,112,'Test','B','Club B'),(3,115,'Test','E','Club A'))]
        pairs=[{'ID':ident,'EventID':1,'Team':1} for ident in (21,22)]
        for category,entrants in (('5',people),('6',pairs)):
            self.put('/tournament_players.php',json.dumps(entrants),{'event':'1','customer':'24','getStats':'1','agecategoryid_players':category})
        def group(ident,entrants):
            lines=''.join(f'<tr><td><a onclick="loadPlayer(24,1,{entrant},0)">{label}</a></td></tr>' for entrant,label in entrants)
            return f'<table class="groupTable"><caption><button onclick="loadSchedule(\'{ident}\')">Results</button></caption>{lines}</table>'
        form={'event':'1','customer':'24','getStats':'1'}
        self.put('/rounds_schedule2.php',group('100',((1,'Testopoulos A.'),(2,'Test B.'),(3,'Test E.'))),{**form,'agecategoryid_groups':'5'})
        self.put('/rounds_schedule2.php',group('200',((21,'Test A. / Test B.'),(22,'Test C. / Test D.'))),{**form,'agecategoryid_groups':'6'})
        self.group_results(*self.GROUP)
        self.put('/rounds_schedule2.php?group=200&customer=24',
                 schedule(1,('30','25-11-08','Test A. / Test B. - Test C. / Test D.','11-9 11-9 11-9','3-0')))
        def side(ident,won,score=''):
            return (f'<li class="game {"winner" if won else ""}"><div class="ko-position">'
                    f'<a onclick="loadPlayer(24,1,{ident})">P</a>{score}</div></li>')
        def game(ident,group_id):
            return f'<li data-gameid="{ident}" data-groupid="{group_id}"><div class="game-info">25-11-09 / 10:00 / Table:1</div></li>'
        bracket=('<div class="panel-contents"><ul class="koround">'+side(1,True)+game('20','300')+side(2,False)+
                 '<li class="game"><div class="ko-position ko-bye">BYE</div></li>'+game('21','301')+side(3,True)+'</ul>'
                 '<ul class="koround">'+side(1,True,'<span>5,5,5</span>')+game('22','302')+side(3,False)+'</ul>'
                 '<ul class="koround"><div class="tournamentWinner ko-position"><a onclick="loadPlayer(24,1,1)">P</a>'
                 '<span>-8,7,9,6</span></div></ul></div>')
        self.put('/tournament_ko_games.php',bracket,{**form,'agecategoryid_ko':'5','series':'1'})
        if details:
            for group_id in self.BRACKET:self.bracket_detail(group_id)

    def group_results(self,*games):
        self.put('/rounds_schedule2.php?group=100&customer=24',schedule(0,*games))

    def bracket_detail(self,group_id):
        self.put(f'/rounds_schedule2.php?group={group_id}&customer=24',schedule(0,self.BRACKET[group_id]))

    def league(self):
        link=f'{BASE}/tournament_groups_league.php?event=777&customer=24'
        self.put('/customer/24/event/777',f"<a onclick=\"loadQueryResults('{link}')\">League</a>")
        self.put('/tournament_groups_league.php?event=777&customer=24','<select name="agecategoryid_league"><option value="5">Men</option></select>')
        self.put('/tournament_groups_league.php',"<button onclick=\"loadSchedule('88', '1')\">Results</button>",
                 {'event':'777','customer':'24','getStats':'1','agecategoryid_league':'5'})
        self.put('/tournament_groups_league.php?group=88&customer=24','<table class="scheduleTable"><tr id="game-201"><td>1</td>'
                 '<td>25-10-04 / 12:00</td><td>1</td><td>Club A - Club B</td><td></td><td>2-0</td></tr></table>')
        self.put('/game-team.php?game=201&customer=24','<a href="/admin/ajax/team_games.php?game=201">sheet</a>')
        single,_=test_ttscore.SourceTests().sample()
        double,_=test_ttscore.SourceTests().sample()
        double['team_games'].update(ID='2',Home_2='13',Away_2='14')
        double.update(homep_2={'AM':'113','FirstName':'C','LastName':'Test'},awayp_2={'AM':'114','FirstName':'D','LastName':'Test'})
        self.put('/admin/ajax/team_games.php?game=201&customer=24',json.dumps({'data':[single,double]}))


class HistoryTests(unittest.TestCase):
    def test_future_individual_result_is_excluded_from_available_snapshot(self):
        class Client:
            def get(self,*args):
                return ('<script>refreshScheduleTable(0)</script><table id="scheduleTable">'
                        '<tr id="game-1"><td>1</td><td>26-11-21 / 12:00</td><td>1</td>'
                        '<td>A - B</td><td>11-5 11-5 11-5</td><td>3-0</td></tr></table>'),'scores'
        imp=History(Client());imp.result_cutoff='2026-11-20';imp.counts={}
        imp.import_schedule('8','groups','Men','1',{}, {})
        self.assertEqual(imp.data['matches'],{})
        self.assertEqual(imp.coverage['issues'][0]['reason'],'result_after_snapshot_cutoff')
    def test_explicit_scores(self):
        row=game_score(['1','25-11-29 / 18:00','1','A - B','11-5 5-11 11-8 11-7','3 - 1'])
        self.assertEqual(row['games'],'11:5|5:11|11:8|11:7')
        self.assertEqual(row['date'],'2025-11-29')
    def test_unplayed_not_result(self):
        self.assertIsNone(game_score(['','','','','','0 - 0']))
    def test_walkover_not_invented(self):
        with self.assertRaisesRegex(DataError,'walkover_excluded'):
            game_score(['1','25-11-29 / 18:00','','A - B','W.O','3-0'])
    def test_unknown_score_is_flagged(self):
        with self.assertRaisesRegex(DataError,'unrecognized_final_score'):
            game_score(['1','25-11-29 / 18:00','','A - B','','unknown'])
    def test_game_totals_mismatch(self):
        with self.assertRaises(DataError):game_score(['1','25-11-29 / 18:00','','A - B','11-5 11-5 11-5','3-1'])
    def test_row_without_a_final_score_is_not_a_result(self):
        self.assertIsNone(game_score(['1','25-11-29 / 18:00','','BYE - B','','']))
    def test_final_score_no_match_can_end_on_is_flagged(self):
        for score in ('2-1','3-3','5-0'):
            with self.subTest(score=score),self.assertRaisesRegex(DataError,'unresolved_final_score'):
                game_score(['1','25-11-29 / 18:00','','A - B','11-5 11-5 11-5',score])
    def test_game_scores_in_another_notation_are_flagged_not_reinterpreted(self):
        for points in ('','11:5, 11:5, 11:5','RET'):
            with self.subTest(points=points),self.assertRaisesRegex(DataError,'nonstandard_game_scores'):
                game_score(['1','25-11-29 / 18:00','','A - B',points,'3-0'])
    def test_bracket_identity_binding(self):
        html='<ul class="koround"><li><a onclick="loadPlayer(24,819,1)">A</a></li><li data-gameid="99" data-groupid="42"></li><li><a onclick="loadPlayer(24,819,2)">B</a></li></ul>'
        self.assertEqual(ko_groups(html),{'42':{'99':['1','2']}})
    def test_pair_without_identity_stays_unresolved(self):
        html='<ul class="koround"><li>A / B</li><li data-gameid="99" data-groupid="42"></li><li>C / D</li></ul>'
        self.assertEqual(ko_groups(html),{'42':{'99':[None,None]}})
    def test_resolved_team_double(self):
        entry,fixture=test_ttscore.SourceTests().sample()
        entry['team_games'].update(Home_2='13',Away_2='14')
        entry['homep_2']={'AM':'113','FirstName':'C','LastName':'Test'}
        entry['awayp_2']={'AM':'114','FirstName':'D','LastName':'Test'}
        row=History(None).team_match(entry,'1',fixture,'hash','Men','1')
        self.assertEqual(row['winner_side'],'1')
        self.assertEqual(row['partner1_id'],'httf-113')
        self.assertNotIn('winner_id',row)
        self.assertEqual(row['identity_status'],'resolved_members')


class TraversalTests(unittest.TestCase):
    def test_same_abbreviation_in_different_groups_does_not_merge_players(self):
        tables=''.join(
            f'<table class="groupTable"><caption><button onclick="loadSchedule(\'{g}\')">Results</button></caption>'
            f'<tr><td><a onclick="loadPlayer(24,8,{a},0)">Same A.</a></td></tr>'
            f'<tr><td><a onclick="loadPlayer(24,8,{b},0)">Opponent B.</a></td></tr></table>'
            for g,a,b in [('100','1','2'),('200','3','4')])
        class FakeClient:
            def get(self,path,form=None):
                if '?group=' in path:
                    game='10' if 'group=100&' in path else '20'
                    return ('<script>refreshScheduleTable(0)</script>'
                            f'<table id="scheduleTable"><tr id="game-{game}"><td>1</td><td>20-01-01 / 10:00</td>'
                            '<td>1</td><td>Same A. - Opponent B.</td><td>11-5 11-5 11-5</td><td>3-0</td></tr></table>'),'scores'
                if form:return tables,'groups'
                return '<select name="agecategoryid_groups"><option value="1">Men</option></select>','selector'
        imp=History(FakeClient())
        imp.participants=lambda *args:{str(n):{'player':'p'+str(n),'team':0,'club':''} for n in range(1,5)}
        imp.counts={'categories_discovered':0,'categories_selected':0,'groups_visited':0,'singles':0,'doubles':0,'unplayed_or_bye':0}
        imp.phase('8','groups','/rounds_schedule2.php?event=8&customer=24','agecategoryid_groups')
        self.assertEqual(imp.data['matches']['ttscore-game-10']['player1_id'],'p1')
        self.assertEqual(imp.data['matches']['ttscore-game-20']['player1_id'],'p3')
        self.assertEqual(imp.coverage['issues'],[])
    def test_next_page_is_followed_and_cycles_fail(self):
        class FakeClient:
            def __init__(self):self.paths=[]
            def get(self,path,form=None):
                self.paths.append(path)
                if form is None and '?' in path and 'page=' not in path:
                    return '<select name="agecategoryid_groups"><option value="1">Men</option></select>','selector'
                return '<a onclick="nextPage(\'https://app.ttscore.io/rounds_schedule2.php?tournament=1&customer=24&page=1\')">Next</a>','body'
        client=FakeClient();imp=History(client)
        imp.participants=lambda *args:{}
        imp.counts={'categories_discovered':0,'categories_selected':0,'groups_visited':0}
        imp.phase('1','groups','/rounds_schedule2.php?event=1&customer=24','agecategoryid_groups')
        self.assertTrue(any('cyclic' in issue['reason'] for issue in imp.coverage['issues']))
        self.assertEqual(imp.counts.get('categories_visited',0),0)
        self.assertIn('/rounds_schedule2.php?tournament=1&customer=24&page=1',client.paths)
    def test_duplicate_game_not_double_counted(self):
        imp=History(None);row={'id':'a','event_id':'e','date':'2020-01-01','score1':'3','score2':'0','games':'11:5|11:5|11:5'}
        imp.put('matches',row);imp.put('matches',{**row,'phase':'consolation'})
        self.assertEqual(len(imp.data['matches']),1)
        with self.assertRaisesRegex(DataError,'conflicting'):imp.put('matches',{**row,'score2':'1'})

class IdentitySafetyTests(unittest.TestCase):
    def test_unsupported_event_reports_issue(self):
        class FakeClient:
            def get(self,*args):return '<h1>Team tournament</h1>','source'
        imp=History(FakeClient());imp.data['events']['ttscore-8']={'end_date':'2020-01-01'}
        coverage=imp.event('8')
        self.assertEqual(coverage['issues'],1)
        self.assertEqual(coverage['status'],'partial')
        self.assertFalse(coverage['historical_complete'])
    def test_public_participant_payload_is_allowlisted(self):
        import json
        class FakeClient:
            def get(self,*args):
                return json.dumps([{'ID':1,'EventID':8,'Team':0,'AM':123,'FirstName':'Test','LastName':'Athlete','clubname':'Club','Email':'private@example.org','Phone':'private','Birthday':2000,'Notes':'private'}]),'source'
        imp=History(FakeClient());mapping=imp.participants('8','1')
        self.assertEqual(mapping['1']['player'],'httf-123')
        published=json.dumps(imp.data)
        self.assertNotIn('private',published)
        self.assertNotIn('Birthday',published)
    def test_cache_failure_is_not_a_coverage_gap(self):
        from ttscore import SourceAccessError
        class FakeClient:
            def get(self,path,form=None):
                if path.startswith('/customer/24/event/'):
                    return "loadQueryResults('https://app.ttscore.io/rounds_schedule2.php?event=8&customer=24')",'source'
                raise SourceAccessError('Offline cache miss')
        imp=History(FakeClient());imp.data['events']['ttscore-8']={'end_date':'2020-01-01'}
        with self.assertRaises(SourceAccessError):imp.event('8')
    def test_bracket_series_one_is_the_knockout_and_any_other_series_a_consolation(self):
        class FakeClient:
            def get(self,*args):
                return ''.join(f"loadQueryResults('https://app.ttscore.io/tournament_ko_games.php?event=8&customer=24&series={n}')"
                               for n in (1,2)),'source'
        imp=History(FakeClient());imp.data['events']['ttscore-8']={'end_date':'2020-01-01'}
        routed=[];imp.phase=lambda event,phase,path,field,series,limit:routed.append((phase,field,series))
        record=imp.event('8',as_of='2021-01-01')
        self.assertEqual(routed,[('knockout','agecategoryid_ko','1'),('consolation','agecategoryid_ko','2')])
        self.assertEqual(record['phases'],['knockout','consolation'])
    def test_bracket_link_without_a_series_is_reported_and_the_other_views_are_still_read(self):
        class FakeClient:
            def get(self,*args):
                return ("loadQueryResults('https://app.ttscore.io/rounds_schedule2.php?event=8&customer=24')"
                        "loadQueryResults('https://app.ttscore.io/tournament_ko_games.php?event=8&customer=24')"),'source'
        imp=History(FakeClient());imp.data['events']['ttscore-8']={'end_date':'2020-01-01'}
        routed=[];imp.phase=lambda event,phase,path,field,series,limit:routed.append((phase,field,series))
        record=imp.event('8',as_of='2021-01-01')
        self.assertEqual(routed,[('groups','agecategoryid_groups',None)])
        self.assertEqual(imp.coverage['issues'],[{'event':'8','phase':'navigation','reason':'bracket_link_without_series','source_id':'source'}])
        # The event is never passed off as fully read: the issue is counted and the status says partial.
        self.assertEqual((record['phases'],record['issues'],record['status']),(['groups'],1,'partial'))


class ScheduleTests(unittest.TestCase):
    def importer(self,pages):
        """pages: {path prefix: response body, or the error retrieving it raises}; anything else fails the test."""
        class FakeClient:
            def get(self,path,form=None):
                for prefix,answer in pages.items():
                    if path.startswith(prefix):
                        if isinstance(answer,Exception):raise answer
                        return answer,'source'
                raise AssertionError('Unexpected request: '+path)
        imp=History(FakeClient());imp.counts={'singles':0,'doubles':0,'unplayed_or_bye':0}
        return imp
    def test_doubles_keep_the_source_pair_labels_and_claim_no_athlete_identity(self):
        imp=self.importer({'/rounds_schedule2':schedule(1,
            ('30','25-11-08','Test A. / Test B. - Test C. / Test D.','9-11 11-9 9-11 9-11','1-3'),
            ('31','25-11-08','Test A. / Test B.','11-9 11-9 11-9','3-0'))})
        imp.import_schedule('8','groups','Men Doubles','200',{},{})
        self.assertEqual(list(imp.data['doubles']),['ttscore-game-30'])
        row=imp.data['doubles']['ttscore-game-30']
        self.assertEqual((row['side1_name'],row['side2_name'],row['winner_side']),('Test A. / Test B.','Test C. / Test D.','2'))
        self.assertEqual(row['identity_status'],'source_pair_labels_only')
        self.assertFalse({'player1_id','partner1_id','player2_id','partner2_id','winner_id'}&set(row))
        self.assertEqual((imp.data['players'],imp.data['matches'],imp.counts['doubles']),({},{},1))
        # A label that does not name two sides is left for review, never split by guesswork.
        self.assertEqual([(i['game'],i['reason']) for i in imp.coverage['issues']],[('31','ambiguous_pair_labels')])
    def test_broken_team_score_sheet_is_left_for_review_without_losing_the_fixture_before_it(self):
        entry,_=test_ttscore.SourceTests().sample()
        imp=self.importer({'/rounds_schedule2':schedule(2,('2','20-01-01','Club A - Club B','','1-0'),('3','20-01-02','Club A - Club B','','1-0')),
                           '/game-team':'/admin/ajax/team_games.php?game=2',
                           '/admin/ajax/team_games.php?game=2':json.dumps({'data':[entry]}),
                           '/admin/ajax/team_games.php?game=3':'<h1>Sign in</h1>'})
        imp.import_schedule('8','groups','Team','7',{},{})
        summary=imp.coverage['team_tournaments']['8']
        self.assertEqual(list(imp.data['fixtures']),['ttscore-game-2'])
        self.assertEqual((summary['fixtures_discovered'],summary['fixtures_imported'],summary['review_rows']),(2,1,1))
        self.assertEqual([(i['game'],i['phase']) for i in imp.coverage['issues']],[('3','groups')])
    def test_team_score_sheet_that_cannot_be_retrieved_aborts_instead_of_becoming_a_gap(self):
        imp=self.importer({'/rounds_schedule2':schedule(2,('2','20-01-01','Club A - Club B','','1-0')),
                           '/game-team':SourceAccessError('Offline cache miss: GET /game-team.php?game=2&customer=24 None')})
        with self.assertRaisesRegex(SourceAccessError,'Offline cache miss'):imp.import_schedule('8','groups','Team','7',{},{})
        self.assertEqual(imp.coverage['issues'],[])
        self.assertEqual(imp.coverage['team_tournaments']['8']['review_rows'],0)


class OfflineEventTests(unittest.TestCase):
    """One tournament read through the real client, offline, from the synthetic source."""
    def setUp(self):
        no_network(self)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.cache=Path(tmp.name)/'cache';self.source=Source(self.cache)
    def importer(self,**modes):
        imp=History(Client(self.cache,offline=True))
        imp.data['events']['ttscore-1']={'id':'ttscore-1','start_date':'2025-11-08','end_date':'2025-11-09'}
        for name,value in modes.items():setattr(imp,name,value)
        return imp
    def test_groups_doubles_and_bracket_are_read_from_their_result_pages(self):
        self.source.tournament()
        imp=self.importer();record=imp.event('1',as_of='2026-11-20')
        self.assertEqual(record['phases'],['groups','knockout'])
        self.assertEqual({i.removeprefix('ttscore-game-'):m['phase'] for i,m in imp.data['matches'].items()},
                         {'10':'groups','11':'groups','20':'knockout','22':'knockout'})
        final=imp.data['matches']['ttscore-game-22']
        self.assertEqual((final['player1_id'],final['player2_id'],final['winner_id'],final['games']),
                         ('httf-111','httf-115','httf-111','8:11|11:7|11:9|11:6'))
        self.assertEqual(list(imp.data['doubles']),['ttscore-game-30'])
        # The group game that was not played and the bye are counted, not published or reported as gaps.
        self.assertEqual((record['unplayed_or_bye'],record['groups_visited'],record['categories_visited']),(2,5,3))
        self.assertEqual(imp.coverage['issues'],[])
        self.assertEqual(record['status'],'public_views_traversed')
        self.assertNotIn('retrieval_mode',record)
        self.assertNotIn('private',json.dumps(imp.data))
    def test_compact_reading_takes_results_from_the_bracket_and_skips_an_explicit_bye(self):
        self.source.tournament(details=False)  # the cache holds no bracket detail page at all
        imp=self.importer(compact_brackets=True,skip_bracket_byes=True);record=imp.event('1',as_of='2026-11-20')
        self.assertEqual(record['retrieval_mode'],'compact_brackets_v2')
        self.assertEqual((record['compact_bracket_matches'],record['explicit_bracket_byes'],record['unplayed_or_bye']),(2,1,1))
        self.assertEqual(sorted(imp.data['matches']),['ttscore-game-10','ttscore-game-11','ttscore-game-20','ttscore-game-22'])
        self.assertEqual(imp.data['matches']['ttscore-game-22']['games'],'8:11|11:7|11:9|11:6')
        self.assertEqual(imp.coverage['issues'],[])
    def test_compact_reading_without_bye_skipping_still_looks_the_bye_up(self):
        self.source.tournament(details=False)
        with self.assertRaisesRegex(SourceAccessError,r'Offline cache miss: GET /rounds_schedule2\.php\?group=301'):
            self.importer(compact_brackets=True).event('1',as_of='2026-11-20')
        self.source.bracket_detail('301')
        imp=self.importer(compact_brackets=True);record=imp.event('1',as_of='2026-11-20')
        self.assertEqual((record['retrieval_mode'],record['compact_bracket_matches'],record['unplayed_or_bye']),('compact_brackets_v1',2,2))
        self.assertNotIn('explicit_bracket_byes',record)
        self.assertEqual(imp.coverage['issues'],[])
    def test_phase_whose_selector_changed_is_reported_and_the_bracket_is_still_read(self):
        self.source.tournament()
        self.source.put('/rounds_schedule2.php?event=1&customer=24','<h1>Sign in</h1>')
        imp=self.importer();record=imp.event('1',as_of='2026-11-20')
        self.assertEqual(imp.coverage['issues'],[{'event':'1','phase':'groups','reason':'Source schema changed: missing selector agecategoryid_groups'}])
        self.assertEqual(sorted(imp.data['matches']),['ttscore-game-20','ttscore-game-22'])
        self.assertEqual((record['phases'],record['issues'],record['status']),(['groups','knockout'],1,'partial'))


class BackfillRunTests(unittest.TestCase):
    """main() in this process: a temporary project root, an offline cache, and every path given explicitly."""
    def setUp(self):
        no_network(self)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        folder=Path(tmp.name)
        self.root,self.cache,self.out,self.checkpoints=folder/'project',folder/'cache',folder/'out',folder/'checkpoints'
        source=Source(self.cache);source.tournament();source.league()
        (self.root/'data').mkdir(parents=True)
        (self.root/'data'/'verified_events.json').write_text('[]')
        self.plan=self.root/'data'/'backfill-plan.json'
        self.plan.write_text(json.dumps({'events':[{'event':'1','season':'2025-26'}]}))
        # The archive as it was before any backfill: the public listing and the first league.
        first=Importer(Client(self.cache,offline=True));first.catalog();first.league('777')
        with contextlib.redirect_stdout(io.StringIO()):first.export(self.root/'imports')
        self.published=(self.root/'imports'/'provenance.json').read_bytes()
    def run_main(self,*options,offline=True):
        argv=['historical.py',*options,'--output',str(self.out),'--cache',str(self.cache),'--checkpoint',str(self.checkpoints)]
        if offline:argv.append('--offline')
        printed,self.errors=io.StringIO(),io.StringIO()
        with patch.object(historical,'ROOT',self.root),patch.object(sys,'argv',argv), \
                contextlib.redirect_stdout(printed),contextlib.redirect_stderr(self.errors):
            historical.main()
        return printed.getvalue()
    def coverage(self):
        return json.loads((self.out/'provenance.json').read_text())['coverage']
    def test_planned_event_joins_the_archive_and_the_first_league_keeps_its_doubles(self):
        printed=self.run_main('--balanced')
        self.assertEqual(sorted(rows(self.out,'matches')),
                         ['ttscore-game-10','ttscore-game-11','ttscore-game-20','ttscore-game-22','ttscore-team-game-1'])
        self.assertEqual({i:r['identity_status'] for i,r in rows(self.out,'doubles').items()},
                         {'ttscore-game-30':'source_pair_labels_only','ttscore-team-game-2':'resolved_members'})
        # An athlete already in the archive keeps the published name; the other spelling becomes an alias.
        athlete=rows(self.out,'players')['httf-111']
        self.assertEqual((athlete['name'],athlete['aliases']),('Test A','Testopoulos A'))
        coverage=self.coverage()
        self.assertEqual(coverage['issues'],[])
        self.assertEqual(coverage['events']['1']['status'],'public_views_traversed')
        self.assertEqual((coverage['backfill_plan']['events'],coverage['backfill_plan']['plan_sha256']),(['1'],digest(self.plan.read_bytes())))
        self.assertEqual((coverage['leagues']['777']['status'],coverage['leagues']['777']['doubles_imported']),('retrieved_public_league_rows',1))
        self.assertFalse(coverage['backfill_plan']['historical_complete'])
        self.assertTrue(printed.startswith("1 {'singles': 4, 'doubles': 1,"),printed)
        self.assertEqual((self.root/'imports'/'provenance.json').read_bytes(),self.published)  # the archive it started from is untouched
    def test_every_listed_event_is_attempted_and_one_without_dates_is_recorded_not_guessed(self):
        self.run_main('--all-events','--category-limit','1')
        coverage=self.coverage()
        self.assertEqual(coverage['backfill_plan']['events'],['1','3','777'])
        self.assertEqual((coverage['events']['3']['status'],coverage['events']['3']['singles']),('not_processed',0))
        self.assertEqual([(i['event'],i['phase'],i['reason'].split(';')[0]) for i in coverage['issues']],
                         [('3','event','Event is ongoing, future-dated, or undated')])
        # Only the first category of each view was read, so the tournament is partial and its doubles are absent.
        limited=coverage['events']['1']
        self.assertEqual((limited['status'],limited['categories_discovered'],limited['categories_selected']),('partial',3,2))
        self.assertEqual(list(rows(self.out,'doubles')),['ttscore-team-game-2'])
        self.assertEqual(coverage['events']['777']['phases'],['league'])
        self.assertEqual(sorted(p.name.rsplit('-',1)[0] for p in self.checkpoints.iterdir()),['1-1','3-1','777-1'])
    def test_checkpointed_event_is_replayed_without_asking_the_source_again(self):
        self.run_main('--event','1')
        first=(self.out/'matches.csv').read_bytes()
        shutil.rmtree(self.out)
        forget(self.cache,'/customer/24/event/1')  # a live run would now have to request the event page
        self.run_main('--event','1',offline=False)
        self.assertEqual((self.out/'matches.csv').read_bytes(),first)
        self.assertIn(b'ttscore-game-22',first)
        # An offline replay proves the archive from the cache alone, so it does not trust the checkpoint.
        with self.assertRaisesRegex(SourceAccessError,r'Offline cache miss: GET /customer/24/event/1 '):self.run_main('--event','1')
    def test_missing_source_page_stops_the_backfill_and_exports_nothing(self):
        forget(self.cache,'/rounds_schedule2.php?group=100&customer=24')
        with self.assertRaisesRegex(SourceAccessError,r'Offline cache miss: GET /rounds_schedule2\.php\?group=100'):self.run_main('--event','1')
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.checkpoints.iterdir()),[])
    def test_plan_that_disagrees_with_the_listing_or_names_an_unknown_event_is_refused(self):
        with self.assertRaisesRegex(DataError,'Unknown event'):self.run_main('--event','999')
        self.plan.write_text(json.dumps({'events':[{'event':'1','season':'2024-25'}]}))
        with self.assertRaisesRegex(DataError,'Backfill plan season disagrees with source catalog'):self.run_main('--balanced')
        self.assertFalse(self.out.exists())
    def test_run_without_a_selection_or_with_a_category_limit_below_one_is_refused(self):
        for options,message in (((),'select --event, --balanced, or --all-events'),
                                (('--event','1','--category-limit','0'),'--category-limit must be positive')):
            with self.subTest(options=options):
                with self.assertRaises(SystemExit) as refusal:self.run_main(*options)
                self.assertEqual(refusal.exception.code,2)
                self.assertIn(message,self.errors.getvalue())
        self.assertFalse(self.out.exists() or self.checkpoints.exists())

if __name__=='__main__':unittest.main()
