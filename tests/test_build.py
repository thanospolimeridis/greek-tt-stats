import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import re
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from build import build_site, club_players, data_through, latest_days, match_ranks, pack_match_ranks, pack_rankings, plausible_game, ranking_moves, weekly_digest

class BuildTests(unittest.TestCase):
    def test_hosted_partitions_preserve_results_and_membership(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            match={'id':'m1','event_id':'e1','player1_id':'p1','player2_id':'p2','status':'completed'}
            pair={'id':'d1','event_id':'e1','player1_id':'p1','partner1_id':'p3','player2_id':'p2','partner2_id':'p4'}
            fixture={'id':'f1','event_id':'e1','home_club_id':'c1','away_club_id':'c2'}
            data={'matches':[match],'doubles':[pair],'fixtures':[fixture],'meta':{'verified_results':1}}
            (root/'data'/'catalog.json').write_text(json.dumps(data))
            portable=build_site(root)
            hosted=(root/'dist'/'index.html').read_text()
            payload=json.loads(re.search(r'id="site-data">(.*?)</script>',hosted,re.S)[1])
            self.assertEqual(payload['matches'],[])
            self.assertEqual(payload['meta']['event_match_counts'],{'e1':1})
            self.assertEqual(json.loads((root/'dist'/'version.json').read_text())['release_id'],payload['meta']['release_id'])
            def part(kind,ident):
                return json.loads((root/'dist'/payload['meta']['partitions'][kind][ident]).read_text())
            self.assertEqual(part('event','e1'),{k:data[k] for k in ('matches','doubles','fixtures')})
            self.assertEqual(part('player','p1')['matches'],[match])
            self.assertEqual(part('player','p4')['matches'],[])
            self.assertEqual(part('player','p4')['doubles'],[pair])
            self.assertEqual(part('club','c2')['fixtures'],[fixture])
            self.assertNotEqual(portable,hosted)
            self.assertEqual((root/'dist'/'offline.html').read_text(),portable)
            self.assertEqual(portable,build_site(root))
            self.assertEqual(hosted,(root/'dist'/'index.html').read_text())
    def test_the_share_image_is_published_beside_the_page_that_names_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            (root/'data'/'catalog.json').write_text(json.dumps({'meta':{}}))
            portable=build_site(root)
            self.assertEqual((root/'dist'/'share-image.png').read_bytes(),(root/'src'/'share-image.png').read_bytes())
            for page in (portable,(root/'dist'/'index.html').read_text()):
                self.assertIn('<meta property="og:image" content="https://thanospolimeridis.github.io/greek-tt-stats/share-image.png">',page)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">',page)
            # A checkout without the picture still builds: the weekly update must not stop for it.
            (root/'src'/'share-image.png').unlink();(root/'dist'/'share-image.png').unlink()
            build_site(root)
            self.assertFalse((root/'dist'/'share-image.png').exists())
    def test_release_version_is_stamped_into_both_pages_and_the_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            (root/'data'/'catalog.json').write_text(json.dumps({'meta':{'dataset_sha256':'abc'}}))
            payload=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            unversioned=build_site(root)
            self.assertNotIn('version',payload(unversioned)['meta'])
            self.assertNotIn('version',json.loads((root/'dist'/'version.json').read_text()))
            (root/'VERSION').write_text('1.4.2\n')
            portable=build_site(root)
            hosted=payload((root/'dist'/'index.html').read_text())
            marker=json.loads((root/'dist'/'version.json').read_text())
            self.assertEqual((payload(portable)['meta']['version'],hosted['meta']['version'],marker['version']),('1.4.2',)*3)
            counts={kind:0 for kind in ('events','players','clubs','matches','doubles','fixtures','rankings')}
            self.assertEqual(marker,{'dataset_sha256':'abc','release_id':hosted['meta']['release_id'],'version':'1.4.2','counts':counts})
            # A release changes the page, so open copies of the previous one are told.
            self.assertNotEqual(payload(unversioned)['meta'].get('release_id'),hosted['meta']['release_id'])
            (root/'VERSION').write_text('1.4.3\n')
            build_site(root)
            self.assertNotEqual(json.loads((root/'dist'/'version.json').read_text())['release_id'],marker['release_id'])
            self.assertFalse((root/'data'/'catalog.json').read_text().count('1.4'))
    def test_full_provenance_remains_downloadable_outside_page_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            provenance={'requests':{'unique-request-marker':{'sha256':'abc'}},'coverage':{'historical_complete':False}}
            (root/'data'/'catalog.json').write_text(json.dumps({'meta':{'provenance':provenance}}))
            result=build_site(root)
            self.assertNotIn('unique-request-marker',result)
            self.assertEqual(json.loads((root/'dist'/'provenance.json').read_text()),provenance)
            self.assertEqual(json.loads((root/'dist'/'coverage.json').read_text()),provenance['coverage'])
            self.assertEqual((root/'provenance.json').read_bytes(),(root/'dist'/'provenance.json').read_bytes())
    def test_untrusted_source_text_cannot_break_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            value='</script><script>alert(1)</script> /*INLINE_JS*/ & <b>'
            (root/'data'/'catalog.json').write_text(json.dumps({'name':value}))
            result=build_site(root)
            self.assertNotIn('</script><script>alert(1)',result)
            self.assertIn('\\u003c/script\\u003e',result)
            self.assertIn('/*INLINE_JS*/',result)  # literal source data is not substituted
            self.assertEqual(result,build_site(root))
            self.assertEqual((root/'index.html').read_bytes(),(root/'dist'/'offline.html').read_bytes())


class DoublesPartnerTests(unittest.TestCase):
    """A profile counts the athlete's doubles partners from the athlete's own file
    (doublesPartners in src/app.js), so that file must carry every doubles match
    the athlete is a member of, whole, and the hosted page itself none."""
    def test_each_member_file_carries_the_doubles_match_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            single={'id':'m1','event_id':'e1','player1_id':'p1','player2_id':'p9','status':'completed'}
            pair={'id':'d1','event_id':'e1','date':'2026-02-03','status':'completed','winner_side':'2','score1':1,'score2':3,
                  'identity_status':'resolved_members','player1_id':'p1','partner1_id':'p2','player2_id':'p3','partner2_id':'p4'}
            again={**pair,'id':'d2','winner_side':'1','player2_id':'p5'}
            labels={'id':'d3','event_id':'e1','date':'2026-02-03','status':'completed','winner_side':'1','side1_name':'A / B','side2_name':'C / D',
                    'identity_status':'source_pair_labels_only','player1_id':'','partner1_id':'','player2_id':'','partner2_id':''}
            data={'matches':[single],'doubles':[pair,again,labels],'fixtures':[],'meta':{}}
            (root/'data'/'catalog.json').write_text(json.dumps(data))
            build_site(root)
            payload=json.loads(re.search(r'id="site-data">(.*?)</script>',(root/'dist'/'index.html').read_text(),re.S)[1])
            self.assertEqual(payload['doubles'],[])
            files=payload['meta']['partitions']['player']
            part=lambda ident:json.loads((root/'dist'/files[ident]).read_text())
            for member in ('p1','p2','p4'):
                self.assertEqual(part(member)['doubles'],[pair,again],member)
            self.assertEqual(part('p3')['doubles'],[pair])
            self.assertEqual(part('p5')['doubles'],[again])
            # A match the source gives as pair labels alone belongs to no athlete's file.
            self.assertEqual(sorted(files),['p1','p2','p3','p4','p5','p9'])
            self.assertEqual(part('p9')['doubles'],[])
            self.assertEqual(json.loads((root/'dist'/payload['meta']['partitions']['event']['e1']).read_text())['doubles'],[pair,again,labels])


class FreshnessTests(unittest.TestCase):
    def test_dates_come_from_the_records_and_the_last_source_check(self):
        data={'matches':[{'date':'2026-11-14'},{'date':'2026-11-15'},{}],'fixtures':[{'date':'2026-11-08'}],
              'rankings':[{'date':'2026-08-01'},{'date':'2026-10-01'}],
              'meta':{'provenance':{'coverage':{'batch':{'as_of':'2026-11-20'}}}}}
        self.assertEqual(data_through(data),{'results':'2026-11-15','checked':'2026-11-20','rankings':'2026-10-01'})
        self.assertEqual(data_through({'matches':[{'date':'2026-11-15'}]}),{'results':'2026-11-15'})
        self.assertEqual(data_through({}),{})
    def test_the_site_carries_them_only_when_there_is_something_to_say(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            (root/'data'/'catalog.json').write_text(json.dumps({'meta':{}}))
            self.assertNotIn('data_through',read(build_site(root))['meta'])
            match={'id':'m1','event_id':'e1','date':'2026-11-15','player1_id':'p1','player2_id':'p2','status':'completed'}
            (root/'data'/'catalog.json').write_text(json.dumps({'matches':[match],'doubles':[],'fixtures':[],'meta':{}}))
            portable=build_site(root)
            self.assertEqual(read(portable)['meta']['data_through'],{'results':'2026-11-15'})
            self.assertEqual(read((root/'dist'/'index.html').read_text())['meta']['data_through'],{'results':'2026-11-15'})

def played(ident,date,first,second,score=(3,0),games=None,**extra):
    """A completed single that its first player won."""
    return {'id':ident,'event_id':'e1','date':date,'player1_id':first,'player2_id':second,'winner_id':first,'status':'completed','best_of':5,
            'score1':score[0],'score2':score[1],**({} if games is None else {'games':games}),**extra}

def lost(ident,date,first,second,score=(0,3),games=None,**extra):
    """A completed single that its second player won."""
    return {**played(ident,date,first,second,score,games,**extra),'winner_id':second}

def fixture(ident,date,home,away,score=(4,1),**extra):
    """A completed team fixture."""
    return {'id':ident,'event_id':'league','date':date,'home_club_id':home,'away_club_id':away,'home_score':score[0],'away_score':score[1],'status':'completed',**extra}

class LatestDayTests(unittest.TestCase):
    def test_an_athlete_has_the_wins_and_defeats_of_the_latest_match_day_only(self):
        matches=[played('old','2026-11-21','p1','p2'),played('a','2026-11-28','p1','p2'),lost('b','2026-11-28','p1','p3'),played('c','2026-11-28','p1','p4'),
                 played('d','2026-11-29','p3','p4',event_id='e2'),played('e','2026-11-29','p3','p5')]
        self.assertEqual(latest_days({'matches':matches})['players'],{
            'p1':['2026-11-28',2,1,'e1'],'p2':['2026-11-28',0,1,'e1'],
            'p3':['2026-11-29',2,0,''],                # two competitions on the day: none is named
            'p4':['2026-11-29',0,1,'e2'],'p5':['2026-11-29',0,1,'e1']})

    def test_a_club_has_the_fixtures_of_its_latest_day_as_won_lost_and_drawn(self):
        fixtures=[fixture('old','2026-11-08','c1','c2'),fixture('a','2026-11-15','c1','c2',(4,2)),fixture('b','2026-11-15','c3','c1',(4,0)),
                  fixture('c','2026-11-15','c1','c4',(3,3),event_id='cup'),fixture('d','2026-11-15','','c5',(1,4))]
        self.assertEqual(latest_days({'fixtures':fixtures})['clubs'],{
            'c1':['2026-11-15',1,1,1,''],'c2':['2026-11-15',0,1,0,'league'],'c3':['2026-11-15',1,0,0,'league'],'c4':['2026-11-15',0,0,1,'cup'],
            'c5':['2026-11-15',1,0,0,'league']})       # the side that is named counts though the other is not

    def test_rows_that_do_not_fit_are_left_out_and_nothing_gives_nothing(self):
        self.assertEqual(latest_days({}),{'players':{},'clubs':{}})
        good=played('ok','2026-11-28','p1','p2')
        matches=[good,{},{**good,'id':'undated','date':None},{**good,'id':'odd date','date':'28/11/2027'},{**good,'id':'walkover','date':'2026-12-01','status':'walkover'},
                 {**good,'id':'self','date':'2026-12-01','player2_id':'p1'},{**good,'id':'no winner','date':'2026-12-01','winner_id':'p9'},
                 {**good,'id':'unnamed','date':'2026-12-01','player2_id':''},{**good,'id':'numbered','date':'2026-12-01','player1_id':7,'winner_id':7}]
        self.assertEqual(latest_days({'matches':matches})['players'],{'p1':['2026-11-28',1,0,'e1'],'p2':['2026-11-28',0,1,'e1']})
        fine=fixture('ok','2026-11-15','c1','c2')
        fixtures=[fine,{},{**fine,'id':'undated','date':''},{**fine,'id':'postponed','date':'2026-12-01','status':'scheduled'},{**fine,'id':'self','date':'2026-12-01','away_club_id':'c1'},
                  {**fine,'id':'no score','date':'2026-12-01','home_score':None},{**fine,'id':'text score','date':'2026-12-01','away_score':'1'},
                  {**fine,'id':'nobody','date':'2026-12-01','home_club_id':None,'away_club_id':None}]
        self.assertEqual(latest_days({'fixtures':fixtures})['clubs'],{'c1':['2026-11-15',1,0,0,'league'],'c2':['2026-11-15',0,1,0,'league']})
        # A competition without a usable id is not named.
        self.assertEqual(latest_days({'matches':[{**good,'event_id':7}]})['players']['p1'],['2026-11-28',1,0,''])

    def test_the_order_of_the_input_changes_nothing(self):
        matches=[played(f'm{i}',f'2026-11-{10+i%5:02d}',f'p{i%4}',f'p{(i+1)%4}',event_id=f'e{i%2}') for i in range(24)]
        fixtures=[fixture(f'f{i}',f'2026-11-{10+i%3:02d}',f'c{i%3}',f'c{(i+1)%3}',(i%5,2)) for i in range(18)]
        straight=json.dumps(latest_days({'matches':matches,'fixtures':fixtures}))
        self.assertEqual(json.dumps(latest_days({'matches':matches[::-1],'fixtures':fixtures[::-1]})),straight)
        self.assertEqual(list(json.loads(straight)['players']),sorted(json.loads(straight)['players']))

    def test_both_pages_carry_the_summary_and_a_site_without_results_has_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            (root/'data'/'catalog.json').write_text(json.dumps({'matches':[],'doubles':[],'fixtures':[],'meta':{}}))
            self.assertNotIn('latest',read(build_site(root))['meta'])
            catalog=ranked_catalog()
            catalog['fixtures']=[fixture('f1','2025-03-02','c1','c2')]
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            portable=read(build_site(root))
            hosted=read((root/'dist'/'index.html').read_text())
            # The hosted page holds no results, so the summary is all the home page knows of them.
            self.assertEqual((hosted['matches'],hosted['fixtures']),([],[]))
            self.assertEqual(hosted['meta']['latest'],portable['meta']['latest'])
            self.assertEqual(hosted['meta']['latest'],{
                'players':{'p1':['2025-03-01',0,1,'e1'],'p2':['2025-03-01',1,0,'e1'],'px':['2025-01-15',2,0,'e1'],'py':['2025-01-15',0,1,'e1'],'w1':['2025-01-15',0,1,'e1']},
                'clubs':{'c1':['2025-03-02',1,0,0,'league'],'c2':['2025-03-02',0,1,0,'league']}})

class DigestTests(unittest.TestCase):
    def test_the_week_is_the_seven_days_up_to_the_newest_completed_single(self):
        matches=[played('a','2026-11-29','p1','p2'),played('b','2026-11-23','p3','p1',event_id='e2'),played('old','2026-11-22','p4','p5'),
                 played('walkover','2026-12-05','p6','p7',status='walkover'),played('undated','','p6','p7'),{**played('no-date','2026-11-29','p6','p7'),'date':None},
                 played('slashes','29/11/2026','p6','p7'),played('no-such-day','2026-11-31','p6','p7')]
        digest=weekly_digest({'matches':matches})
        self.assertEqual({k:digest[k] for k in ('from','to','matches','events','players')},
                         {'from':'2026-11-23','to':'2026-11-29','matches':2,'events':2,'players':3})
        self.assertEqual(weekly_digest({'matches':matches},days=1)['matches'],1)
    def test_a_row_that_does_not_fit_is_left_out_and_never_stops_the_build(self):
        odd=[{'id':'bare','status':'completed','date':'2026-11-29'},played('no-winner','2026-11-29','p1','p2',winner_id=''),
             played('stranger','2026-11-29','p1','p2',winner_id='p9'),played('self','2026-11-29','p1','p1'),
             played('number','2026-11-29','p1','p2',player2_id=7),played('nameless','2026-11-29','','p2')]
        self.assertIsNone(weekly_digest({'matches':odd}))
        self.assertIsNone(weekly_digest({'matches':[]}))
        self.assertIsNone(weekly_digest({}))
        # A row with nothing but its players and winner is counted, and feeds no list.
        thin={'id':'thin','date':'2026-11-29','player1_id':'p1','player2_id':'p2','winner_id':'p2','status':'completed'}
        self.assertEqual(weekly_digest({'matches':odd+[thin]},{'thin':('2026-11-01','Men',None,None)}),
                         {'from':'2026-11-23','to':'2026-11-29','matches':1,'events':0,'players':2,'best_wins':[],'closest':[],'most_wins':[]})
        # Scores and games of the wrong kind are ignored; the match still counts as a win.
        for score,games in ((('3','0'),[[11,5]]*3),((3,None),None),((3,0),'11:5'),((3,0),[[11,5],[11,5],None]),((-3,0),[])):
            digest=weekly_digest({'matches':[played('x','2026-11-29','p1','p2',score,games),played('y','2026-11-29','p1','p3',score,games)]})
            self.assertEqual([(r['player'],r['won'],r['lost']) for r in digest['most_wins']],[('p1',2,0)],(score,games))
    def test_best_wins_are_the_best_of_each_list_with_no_athlete_and_no_opponent_twice(self):
        matches=[played('a','2026-11-27','p1','p2',(3,1)),played('b','2026-11-28','p1','p3',(3,2)),played('c','2026-11-28','p4','p5'),
                 lost('d','2026-11-28','p7','p6',(1,3)),played('e','2026-11-28','p8','p9'),played('f','2026-11-28','p10','p11'),
                 played('g','2026-11-29','p12','p13'),played('h','2026-11-29','p14','p15'),played('i','2026-11-29','p14','p3'),
                 played('j','2026-11-29','p16','p17')]
        context={'a':('2026-11-01','Men',40,10),'b':('2026-11-01','Men',40,5),'c':('2026-11-01','Men',3,8),'d':('2026-11-01','Women',10,25),
                 'e':('2026-11-01','Men',None,4),'f':('2026-11-01','Men',7,7),'g':('2026-11-01','Men',90,10),'i':('2026-11-01','Men',60,5),
                 'j':('2026-11-01','Women',30,12)}
        men=[{'player':'p14','position':60,'beaten':5,'category':'Men','event':'e1','score':[3,0]},   # level with p1 on the opponent: the lower-placed winner
             {'player':'p12','position':90,'beaten':10,'category':'Men','event':'e1','score':[3,0]},
             # p1 beat the #5 too, but that opponent is taken: p1's other win stands, once
             {'player':'p1','position':40,'beaten':10,'category':'Men','event':'e1','score':[3,1]}]
        women=[{'player':'p6','position':25,'beaten':10,'category':'Women','event':'e1','score':[3,1]},  # won as the second player
               {'player':'p16','position':30,'beaten':12,'category':'Women','event':'e1','score':[3,0]}]
        # Each list is taken on its own: the women's #10 and #12 do not push the men's #10 out.
        self.assertEqual(weekly_digest({'matches':matches},context)['best_wins'],men[:2]+women)
        self.assertEqual(weekly_digest({'matches':matches},context,per_list=1)['best_wins'],men[:1]+women[:1])
        everyone=weekly_digest({'matches':matches},context,per_list=10)['best_wins']
        # Not listed at any length: the higher-placed winner (c), a winner with no position (e), level positions (f), no ranking in force (h).
        self.assertEqual(everyone,men+women)
        self.assertEqual(weekly_digest({'matches':matches})['best_wins'],[])
        # The beaten opponent is a position, never an identity.
        self.assertFalse(any(value in ('p2','p3','p7','p13','p17') for row in everyone for value in row.values()))
    def test_closest_matches_went_to_a_final_game_and_are_ordered_by_its_length(self):
        five=lambda last:[[11,9],[9,11],[11,9],[9,11],last]
        matches=[played('x','2026-11-28','p1','p2',(3,2),five([12,10])),
                 lost('y','2026-11-28','p3','p4',(2,3),[[11,5],[5,11],[11,5],[5,11],[14,16]]),
                 played('straight','2026-11-28','p5','p6',(3,0),[[11,9]]*3),
                 played('typo','2026-11-28','p7','p8',(3,2),five([85,83])),
                 played('short','2026-11-28','p9','p10',(3,2),five([12,10])[:4]),
                 played('other-result','2026-11-28','p11','p12',(3,2),[[11,9],[11,9],[11,9],[9,11],[12,10]]),
                 played('seven','2026-11-28','p13','p14',(4,1),five([12,10]),best_of=7),
                 played('no-best-of','2026-11-29','p15','p16',(3,2),five([11,9]),best_of=None),
                 played('longer','2026-11-27','p17','p18',(3,2),[[13,11],[9,11],[11,9],[9,11],[12,10]]),
                 played('newer','2026-11-29','p19','p20',(3,2),five([12,10]))]
        digest=weekly_digest({'matches':matches},limit=10)
        self.assertEqual([(r['winner'],r['loser'],r['games'][-1]) for r in digest['closest']],
                         [('p4','p3',[16,14]),      # the longest final game, turned to the winner's side
                          ('p17','p18',[12,10]),    # level on the final game: more points in the whole match
                          ('p19','p20',[12,10]),    # level on both: the newer day
                          ('p1','p2',[12,10]),
                          ('p15','p16',[11,9])])    # no "best of" recorded: five games are taken as the full distance
        self.assertEqual(digest['closest'][0],{'winner':'p4','loser':'p3','event':'e1','score':[3,2],
                                               'games':[[5,11],[11,5],[5,11],[11,5],[16,14]]})
        self.assertEqual(len(weekly_digest({'matches':matches})['closest']),3)
    def test_a_game_must_be_possible_to_be_put_forward(self):
        for game in ([11,9],[9,11],[11,0],[12,10],[22,20],(50,48)):
            self.assertTrue(plausible_game(game),game)
        for game in ([11,10],[13,10],[10,8],[9,9],[85,83],[52,50],[11],[11,9,2],[11,'9'],[11.0,9],[True,11],[11,-2],None,'11:9'):
            self.assertFalse(plausible_game(game),game)
    def test_most_wins_need_two_and_are_ordered_by_wins_losses_games_and_points(self):
        clean,close=[[11,2]]*3,[[11,9]]*3
        matches=[played('m1','2026-11-28','p1','a'),played('m2','2026-11-28','p1','b'),played('m3','2026-11-29','p1','c'),
                 played('m4','2026-11-28','p2','a',(3,1)),played('m5','2026-11-28','p2','b'),played('m6','2026-11-29','p2','c'),
                 played('m7','2026-11-28','p4','a',games=close),played('m8','2026-11-28','p4','b',games=close),
                 played('m9','2026-11-28','p6','a',games=clean),lost('m10','2026-11-28','b','p6',games=[[2,11]]*3),
                 played('m11','2026-11-28','p3','a'),played('m12','2026-11-28','p3','b'),played('m13','2026-11-29','c','p3'),
                 played('m14','2026-11-29','p5','c')]
        digest=weekly_digest({'matches':matches},limit=10)
        self.assertEqual(digest['most_wins'],[
            {'player':'p1','won':3,'lost':0,'games':[9,0]},
            {'player':'p2','won':3,'lost':0,'games':[9,1]},   # level on wins and losses: the games difference
            {'player':'p6','won':2,'lost':0,'games':[6,0]},   # level on games too: the points difference
            {'player':'p4','won':2,'lost':0,'games':[6,0]},
            {'player':'p3','won':2,'lost':1,'games':[6,3]}])  # one win (p5, c) is not a list entry
        self.assertEqual([r['player'] for r in weekly_digest({'matches':matches})['most_wins']],['p1','p2','p6'])
    def test_the_order_of_the_input_does_not_change_the_digest(self):
        five=lambda last:[[11,9],[9,11],[11,9],[9,11],last]
        matches=[played(f'm{i}','2026-11-28',f'p{i}',f'q{i}',(3,2),five([12,10])) for i in range(6)]+[played(f'n{i}','2026-11-29',f'p{i}',f'r{i}') for i in range(6)]
        context={m['id']:('2026-11-01','Men',50,10) for m in matches}
        self.assertEqual(weekly_digest({'matches':matches},context),weekly_digest({'matches':matches[::-1]},context))
    def test_both_pages_carry_the_digest_and_a_site_without_results_has_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            (root/'data'/'catalog.json').write_text(json.dumps({'matches':[],'doubles':[],'fixtures':[],'meta':{}}))
            self.assertNotIn('digest',read(build_site(root))['meta'])
            catalog=ranked_catalog()
            catalog['matches']+=[played('up','2025-03-02','p2','p1',(3,2),[[11,9],[9,11],[11,9],[9,11],[12,10]]),played('again','2025-03-03','p2','p3')]
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            portable=read(build_site(root))
            hosted=read((root/'dist'/'index.html').read_text())
            # The hosted page holds no matches, so the digest is all it knows of the week.
            self.assertEqual(hosted['matches'],[])
            self.assertEqual(hosted['meta']['digest'],portable['meta']['digest'])
            self.assertEqual(hosted['meta']['digest'],{'from':'2025-02-25','to':'2025-03-03','matches':4,'events':1,'players':3,
                'best_wins':[{'player':'p2','position':10,'beaten':4,'category':'Men','event':'e1','score':[3,2]}],
                'closest':[{'winner':'p2','loser':'p1','event':'e1','score':[3,2],'games':[[11,9],[9,11],[11,9],[9,11],[12,10]]}],
                'most_wins':[{'player':'p2','won':3,'lost':1,'games':[6,2]}]})

# The records page. Its day rules exist twice (src/app.js draws a profile's form with them), so the
# fixture below is also rendered by tests/smoke.js: both must give what it expects.
from build import best_run, match_days, record_tables, top_places, unbeaten_runs, write_records

FORM_DAYS=json.loads((Path(__file__).resolve().parent/'form-days.json').read_text(encoding='utf-8'))

def form_matches():
    return [{**dict(zip(FORM_DAYS['columns'],row)),'event_id':FORM_DAYS['event']} for row in FORM_DAYS['matches']]

FIVE=[[9,11],[9,11],[11,9],[11,9],[11,9]]  # won from 0-2 down by the first player
SEASONS=[{'id':'e1','season':'2024-25'},{'id':'e2','season':'2025-26'},{'id':'loose'}]

class RecordTests(unittest.TestCase):
    def test_match_days_and_runs_are_those_of_the_fixture_the_page_is_tested_with(self):
        matches=form_matches()
        for player,expected in FORM_DAYS['expected'].items():
            # A profile counts the athlete's completed singles (playerPage in src/app.js).
            done=[m for m in matches if m['status']=='completed' and player in (m['player1_id'],m['player2_id'])]
            days=match_days(done,player)
            self.assertEqual([[d['date'],d['won'],d['lost']] for d in days],expected['days'],player)
            runs=unbeaten_runs(days)
            self.assertEqual([[r['from'],r['to'],r['days'],r['won']] for r in runs],expected['runs'],player)
            best=best_run(runs)
            self.assertEqual(best and [best['from'],best['to'],best['days'],best['won']],expected['best'],player)
            self.assertEqual(match_days(done[::-1],player),days,player)
        tables=record_tables({'matches':matches,'events':[{'id':FORM_DAYS['event'],'season':FORM_DAYS['season']}]})
        self.assertEqual(tables['tables']['']['runs'],FORM_DAYS['expected_runs_list'])
        # A run can span seasons, so no season lists runs of its own.
        self.assertNotIn('runs',tables['tables'][FORM_DAYS['season']])

    def test_a_day_is_read_as_the_page_reads_it(self):
        # Digits other than 0-9 are no date to the page's ISO_DAY, so they are none here.
        odd=[played('arabic','٢٠٢٦-٠١-١٠','p1','p2'),played('long','2026-01-10T10:00','p1','p2'),played('newline','2026-01-10\n','p1','p2'),played('number',20260110,'p1','p2')]
        self.assertEqual(match_days(odd,'p1'),[])
        self.assertEqual(match_days(odd+[played('ok','2026-01-10','p1','p2')],'p1'),[{'date':'2026-01-10','won':1,'lost':0}])
        self.assertEqual(unbeaten_runs([]),[])
        self.assertIsNone(best_run([]))

    def test_wins_are_counted_in_the_season_of_the_competition(self):
        matches=[played(f'a{i}','2024-11-01','p1','p2') for i in range(3)]+[played(f'b{i}','2025-11-01','p1','p2',event_id='e2') for i in range(2)]
        matches+=[played(f'c{i}','2024-11-02','p2','p3') for i in range(2)]+[played('d','2025-11-02','p3','p1',event_id='e2')]
        # A competition without a season, or one the archive does not know, gives its wins to no season.
        matches+=[played(f'x{i}','2025-11-03','p4','p5',event_id='loose') for i in range(9)]+[played(f'y{i}','2025-11-03','p4','p5',event_id='gone') for i in range(9)]
        tables=record_tables({'matches':matches,'events':SEASONS})
        self.assertEqual(tables['format'],'records-v1')
        self.assertEqual(tables['seasons'],['2025-26','2024-25'])
        self.assertEqual(list(tables['tables']),['','2025-26','2024-25'])
        # Level rows share a place; within it the order is by player, then the newer season.
        self.assertEqual(tables['tables']['']['wins'],[[1,'p1','2024-25',3],[2,'p1','2025-26',2],[2,'p2','2024-25',2],[4,'p3','2025-26',1]])
        self.assertEqual(tables['tables']['2024-25']['wins'],[[1,'p1','2024-25',3],[2,'p2','2024-25',2]])
        self.assertEqual(tables['tables']['2025-26']['wins'],[[1,'p1','2025-26',2],[2,'p3','2025-26',1]])

    def test_final_game_wins_follow_the_profile_rule(self):
        matches=[played('five','2025-01-01','p1','p2',(3,2)),lost('five-away','2025-01-02','p2','p1',(2,3)),
                 played('seven','2025-01-03','p1','p2',(4,3),best_of=7),played('default','2025-01-04','p1','p2',(3,2),best_of=None),
                 played('short','2025-01-05','p3','p2',(3,1)),played('five-of-seven','2025-01-06','p3','p2',(4,1),best_of=7),
                 played('no-score','2025-01-07','p3','p2',(None,None)),played('text','2025-01-08','p3','p2',('3','2')),
                 played('upside-down','2025-01-09','p3','p2',(2,3)),played('odd-length','2025-01-10','p3','p2',(3,2),best_of='5')]
        tables=record_tables({'matches':matches,'events':SEASONS})['tables']
        self.assertEqual(tables['']['deciders'],[[1,'p1',4]])
        self.assertEqual(tables['2024-25']['deciders'],[[1,'p1',4]])
        self.assertNotIn('comebacks',tables[''])   # no game lists: nothing says who led

    def test_comebacks_are_best_of_five_wins_from_two_games_down(self):
        turned=[g[::-1] for g in FIVE]
        matches=[played('home','2025-01-01','p1','p2',(3,2),FIVE),lost('away','2025-01-02','p2','p1',(2,3),turned),
                 played('led','2025-01-03','p3','p2',(3,2),[[11,9],[9,11],[9,11],[11,9],[11,9]]),
                 played('one-down','2025-01-04','p3','p2',(3,2),[[9,11],[11,9],[9,11],[11,9],[11,9]]),
                 played('seven','2025-01-05','p3','p2',(4,3),[[9,11],[9,11],[11,9],[11,9],[11,9],[9,11],[11,9]],best_of=7),
                 played('four-games','2025-01-06','p3','p2',(3,1),[[9,11],[11,9],[11,9],[11,9]]),
                 played('other-result','2025-01-07','p3','p2',(3,2),[[9,11],[9,11],[9,11],[11,9],[11,9]]),
                 played('drawn-game','2025-01-08','p3','p2',(3,2),[[9,11],[9,11],[11,11],[11,9],[11,9]]),
                 played('text-games','2025-01-09','p3','p2',(3,2),'9:11 9:11 11:9 11:9 11:9'),
                 played('half-game','2025-01-10','p3','p2',(3,2),[[9,11],[9,11],[11,9],[11,9],[11]]),
                 # As the source typed it: the points are not believable, but who won each game agrees with the score.
                 played('typed','2025-01-11','p4','p2',(3,2),[[88,90],[9,11],[11,9],[11,9],[11,9]])]
        tables=record_tables({'matches':matches,'events':SEASONS})['tables']
        self.assertEqual(tables['']['comebacks'],[[1,'p1',2],[2,'p4',1]])
        self.assertEqual(tables['2024-25']['comebacks'],[[1,'p1',2],[2,'p4',1]])
        self.assertEqual(tables['']['deciders'],[[1,'p3',7],[2,'p1',2],[3,'p4',1]])

    def test_a_list_holds_whole_ties_only(self):
        scored=lambda values:[((v,),[f'p{i}',v]) for i,v in enumerate(values)]
        self.assertEqual(top_places(scored([4,5,4,3,3,3,2]),rows=3,cap=5),[[1,'p1',5],[2,'p0',4],[2,'p2',4]])
        # The tie at the next place is taken whole while it fits, and left out whole when it does not.
        self.assertEqual(top_places(scored([4,5,4,3,3,3,2]),rows=4,cap=6),[[1,'p1',5],[2,'p0',4],[2,'p2',4],[4,'p3',3],[4,'p4',3],[4,'p5',3]])
        self.assertEqual(top_places(scored([4,5,4,3,3,3,2]),rows=4,cap=5),[[1,'p1',5],[2,'p0',4],[2,'p2',4]])
        self.assertEqual(top_places(scored([2,2,2]),rows=10,cap=2),[])
        self.assertEqual(top_places(scored([2,2]),rows=1,cap=2),[[1,'p0',2],[1,'p1',2]])
        self.assertEqual(top_places([],rows=3,cap=5),[])
        # Runs are level only when days and wins both are.
        runs=[((3,4),['a']),((3,5),['b']),((4,4),['c']),((3,4),['d'])]
        self.assertEqual(top_places(runs,rows=10,cap=20),[[1,'c'],[2,'b'],[3,'a'],[3,'d']])
        # The lists of the page: twenty-five athletes level on one win are more than a list holds, so none is named.
        crowd=[played(f'm{i}','2025-01-01',f'p{i:02d}',f'q{i:02d}') for i in range(25)]
        self.assertIsNone(record_tables({'matches':crowd,'events':SEASONS}))
        ahead=crowd+[played('extra','2025-01-02','p07','q07')]
        self.assertEqual(record_tables({'matches':ahead,'events':SEASONS})['tables']['']['wins'],[[1,'p07','2024-25',2]])
        self.assertEqual(len(record_tables({'matches':crowd[:20],'events':SEASONS})['tables']['']['wins']),20)

    def test_a_season_with_nothing_to_list_has_no_page(self):
        # The opening week of a season: more athletes level on one win than a list holds, and nothing else to count.
        opening=[played(f'new{i}','2025-09-06',f'p{i:02d}',f'q{i:02d}',event_id='e2') for i in range(21)]
        before=[played(f'old{i}',f'2025-01-0{1+i}','a','b') for i in range(3)]
        records=record_tables({'matches':opening+before,'events':SEASONS})
        self.assertEqual(records['seasons'],['2024-25'])
        self.assertEqual(set(records['tables']),{'','2024-25'})
        self.assertEqual(records['tables']['']['wins'],[[1,'a','2024-25',3]])
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(set(write_records(records,Path(folder))),{'','2024-25'})
        # One more win ends the tie at the top, and the season has its page.
        ahead=record_tables({'matches':opening+before+[played('new-again','2025-09-07','p05','q06',event_id='e2')],'events':SEASONS})
        self.assertEqual(ahead['seasons'],['2025-26','2024-25'])
        self.assertEqual(ahead['tables']['2025-26'],{'wins':[[1,'p05','2025-26',2]]})

    def test_rows_that_do_not_fit_are_left_out_and_nothing_gives_nothing(self):
        self.assertIsNone(record_tables({}))
        self.assertIsNone(record_tables({'matches':[],'events':[]}))
        good=played('ok','2025-01-01','p1','p2',(3,2),FIVE)
        odd=[{},{'id':'bare','status':'completed','date':'2025-01-01'},{**good,'id':'walkover','status':'walkover'},{**good,'id':'self','player2_id':'p1'},
             {**good,'id':'stranger','winner_id':'p9'},{**good,'id':'no-winner','winner_id':None},{**good,'id':'nameless','player2_id':''},
             {**good,'id':'numbered','player1_id':7,'winner_id':7},{**good,'id':'listed','player2_id':['p2']}]
        self.assertIsNone(record_tables({'matches':odd,'events':SEASONS}))
        events=SEASONS+[{},{'id':7,'season':'2020-21'},{'id':'e9','season':2021},{'id':'e8','season':''}]
        # A competition without a usable season gives its results to the whole archive and to no season.
        for event in ('e9','e8',7,None,['e1']):
            self.assertEqual(record_tables({'matches':[{**good,'event_id':event}],'events':events}),
                             {'format':'records-v1','seasons':[],'tables':{'':{'deciders':[[1,'p1',1]],'comebacks':[[1,'p1',1]],'career':[[1,'p1',1]]}}},event)
        # Two fit rows are counted whatever stands beside them.
        tables=record_tables({'matches':odd+[good,{**good,'id':'again','date':'2025-01-02'}],'events':events})['tables']
        self.assertEqual(tables[''],{'wins':[[1,'p1','2024-25',2]],'runs':[[1,'p1',2,2,'2025-01-01','2025-01-02']],'deciders':[[1,'p1',2]],'comebacks':[[1,'p1',2]],'career':[[1,'p1',2]]})
        # A result without a usable date is a win of its season and is on no match day.
        undated=record_tables({'matches':[{**good,'date':''},{**good,'id':'again','date':None}],'events':SEASONS})['tables']
        self.assertEqual(undated[''],{'wins':[[1,'p1','2024-25',2]],'deciders':[[1,'p1',2]],'comebacks':[[1,'p1',2]],'career':[[1,'p1',2]]})

    def test_the_order_of_the_input_changes_nothing(self):
        matches=[played(f'm{i}',f'2025-01-{1+i%9:02d}',f'p{i%7}',f'p{(i+1+i%3)%7}',(3,2) if i%2 else (3,0),FIVE if i%4==1 else None,event_id=f'e{1+i%2}') for i in range(80)]
        matches+=[played('run1','2025-02-01','z1','z2'),played('run2','2025-02-02','z1','z3'),played('run3','2025-02-01','z4','z2'),played('run4','2025-02-03','z4','z3')]
        straight=json.dumps(record_tables({'matches':matches,'events':SEASONS}))
        self.assertEqual(json.dumps(record_tables({'matches':matches[::-1],'events':SEASONS[::-1]})),straight)
        self.assertEqual(set(json.loads(straight)['tables']['']),{'wins','runs','deciders','comebacks','career'})

    def test_the_hosted_page_loads_the_lists_as_one_file_and_the_portable_page_carries_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            (root/'data'/'catalog.json').write_text(json.dumps({'matches':[],'doubles':[],'fixtures':[],'meta':{}}))
            self.assertNotIn('records',read(build_site(root)))
            self.assertNotIn('records',read((root/'dist'/'index.html').read_text())['meta']['partitions'])
            catalog={'matches':form_matches(),'doubles':[],'fixtures':[],'players':[],'clubs':[],'events':[{'id':FORM_DAYS['event'],'season':FORM_DAYS['season']}],'meta':{}}
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            portable=read(build_site(root))
            hosted=read((root/'dist'/'index.html').read_text())
            expected=record_tables(catalog)
            self.assertEqual(portable['records'],expected)
            self.assertEqual(expected['tables']['']['runs'],FORM_DAYS['expected_runs_list'])
            # The hosted page holds no matches and no lists: #records and each season's page load the one file.
            self.assertNotIn('records',hosted)
            paths=hosted['meta']['partitions']['records']
            self.assertEqual(list(paths),['',FORM_DAYS['season']])
            self.assertEqual(len(set(paths.values())),1)
            self.assertRegex(paths[''],r'^records/records-[0-9a-f]{24}\.json$')
            self.assertEqual(json.loads((root/'dist'/paths['']).read_text()),{'matches':[],'doubles':[],'fixtures':[],'records':expected})
            # A rebuild from other results leaves one file, named by its content.
            catalog['matches']=catalog['matches'][:13]
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            build_site(root)
            again=read((root/'dist'/'index.html').read_text())['meta']['partitions']['records']
            self.assertNotEqual(again[''],paths[''])
            self.assertEqual([p.name for p in (root/'dist'/'records').glob('records-*.json')],[again[''].split('/')[1]])
            self.assertEqual(write_records(expected,root/'dist'),paths)

# Most singles wins in the archive, and seasons without a defeat (career_and_unbeaten in build.py).
from build import PERFECT_WINS, career_and_unbeaten

def streak(player,season_event,wins,start=0,day='2025-01-{:02d}'):
    """`wins` completed singles that `player` won in the competition `season_event`, one a day, each against a new opponent."""
    return [played(f'{player}-{season_event}-{start+i}',day.format(1+(start+i)%28),player,f'{player}-o{start+i}',event_id=season_event) for i in range(wins)]

class CareerAndUnbeatenRecordTests(unittest.TestCase):
    def test_career_wins_count_every_season_and_are_listed_for_the_whole_archive_only(self):
        matches=streak('p1','e1',3)+streak('p1','e2',2,start=3)+streak('p1','loose',1,start=5)+streak('p1','gone',1,start=6)
        matches+=streak('p2','e2',4)+[lost('beaten','2025-02-01','p2','p3',event_id='e2')]
        tables=record_tables({'matches':matches,'events':SEASONS})['tables']
        # A competition without a season, or one the archive does not know, still adds to the career.
        self.assertEqual(tables['']['career'],[[1,'p1',7],[2,'p2',4],[3,'p3',1]])
        self.assertTrue(all('career' not in lists for season,lists in tables.items() if season))

    def test_an_unbeaten_season_needs_the_threshold(self):
        self.assertEqual(PERFECT_WINS,10)
        short=record_tables({'matches':streak('p1','e1',PERFECT_WINS-1),'events':SEASONS})
        self.assertNotIn('perfect',short['tables'][''])
        self.assertNotIn('perfect',short['tables']['2024-25'])
        enough=record_tables({'matches':streak('p1','e1',PERFECT_WINS),'events':SEASONS})['tables']
        self.assertEqual(enough['']['perfect'],[[1,'p1','2024-25',10]])
        self.assertEqual(enough['2024-25']['perfect'],[[1,'p1','2024-25',10]])
        # The page's note names the same number, in both languages.
        page=(Path(__file__).resolve().parents[1]/'src'/'app.js').read_text(encoding='utf-8')
        notes=re.findall(r'rec_perfect_note:"([^"]*)"',page)
        self.assertEqual(len(notes),2)
        self.assertTrue(all(f' {PERFECT_WINS} ' in note for note in notes),notes)

    def test_a_defeat_in_the_season_removes_it(self):
        base=streak('p1','e1',12)+streak('p1','e2',11,start=12)
        tables=record_tables({'matches':base,'events':SEASONS})['tables']
        self.assertEqual(tables['']['perfect'],[[1,'p1','2024-25',12],[2,'p1','2025-26',11]])
        for defeat in (lost('d','2025-03-01','p1','x',event_id='e1'),played('d','2025-03-01','x','p1',event_id='e1'),
                       # A defeat counts whatever its score says: one that tells no result still ends the season.
                       played('d','2025-03-01','x','p1',(None,None),event_id='e1'),played('d','2025-03-01','x','p1',('3','0'),best_of='5',event_id='e1')):
            tables=record_tables({'matches':base+[defeat],'events':SEASONS})['tables']
            self.assertEqual(tables['']['perfect'],[[1,'p1','2025-26',11]],defeat)
            self.assertNotIn('perfect',tables['2024-25'])
            self.assertEqual(tables['2025-26']['perfect'],[[1,'p1','2025-26',11]])
        # A defeat in a competition without a season ends no season; one the archive does not hold as completed is not counted.
        for defeat in (played('d','2025-03-01','x','p1',event_id='loose'),played('d','2025-03-01','x','p1',event_id='gone'),
                       played('d','2025-03-01','x','p1',event_id='e1',status='walkover'),played('d','2025-03-01','x','p1',event_id='e1',winner_id='nobody')):
            tables=record_tables({'matches':base+[defeat],'events':SEASONS})['tables']
            self.assertEqual(tables['']['perfect'],[[1,'p1','2024-25',12],[2,'p1','2025-26',11]],defeat)

    def test_ties_share_a_place_and_a_list_holds_whole_ties_only(self):
        matches=streak('p2','e1',10)+streak('p1','e1',10)+streak('p1','e2',10,start=10)+streak('p3','e2',14)
        records=record_tables({'matches':matches,'events':SEASONS})
        # Level rows share a place; within it the order is by player, then the newer season.
        self.assertEqual(records['tables']['']['perfect'],[[1,'p3','2025-26',14],[2,'p1','2025-26',10],[2,'p1','2024-25',10],[2,'p2','2024-25',10]])
        self.assertEqual(records['tables']['']['career'],[[1,'p1',20],[2,'p3',14],[3,'p2',10]])
        self.assertEqual(records['tables']['2024-25']['perfect'],[[1,'p1','2024-25',10],[1,'p2','2024-25',10]])
        # A tie that would carry a list past its cap is left out whole.
        capped=record_tables({'matches':matches,'events':SEASONS},rows=2,cap=3)['tables']
        self.assertEqual(capped['']['perfect'],[[1,'p3','2025-26',14]])
        self.assertEqual(capped['']['career'],[[1,'p1',20],[2,'p3',14]])
        self.assertEqual(capped['2024-25']['perfect'],[[1,'p1','2024-25',10],[1,'p2','2024-25',10]])

    def test_a_season_with_only_an_unbeaten_athlete_to_list_has_its_page(self):
        # Three athletes level on ten wins are more than the list holds, but only one of them is unbeaten.
        matches=streak('a','e1',10)+streak('b','e1',10)+streak('c','e1',10)
        matches+=[lost('b-lost','2025-02-01','b','x1'),lost('c-lost','2025-02-01','c','x2')]
        records=record_tables({'matches':matches,'events':SEASONS},rows=2,cap=2)
        self.assertEqual(records['seasons'],['2024-25'])
        self.assertEqual(records['tables']['2024-25'],{'perfect':[[1,'a','2024-25',10]]})
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(set(write_records(records,Path(folder))),{'','2024-25'})

    def test_the_order_of_the_input_changes_nothing(self):
        import random
        matches=streak('p1','e1',12)+streak('p2','e1',12)+streak('p2','e2',10,start=12)+streak('p3','e2',11)+streak('p4','e2',13)
        # Several results on one day, a defeat among them: the day's order must not matter.
        matches+=[played(f'same{i}','2025-01-05','p4',f'q{i}',event_id='e2') for i in range(4)]+[lost('same-defeat','2025-01-05','p4','q9',event_id='e2')]
        events=SEASONS+[{'id':'e3','season':'2026-27'}]
        straight=json.dumps(record_tables({'matches':matches,'events':events}))
        for seed in range(5):
            shuffled,order=matches[:],events[:]
            random.Random(seed).shuffle(shuffled);random.Random(seed).shuffle(order)
            self.assertEqual(json.dumps(record_tables({'matches':shuffled,'events':order})),straight,seed)
        built=json.loads(straight)
        self.assertEqual(built['tables']['']['perfect'],[[1,'p1','2024-25',12],[1,'p2','2024-25',12],[3,'p3','2025-26',11],[4,'p2','2025-26',10]])
        self.assertEqual(built['ongoing'],'2025-26')
        self.assertEqual(career_and_unbeaten({},{}),([],{'':[]},None))

    def test_rows_that_do_not_fit_are_left_out_without_raising(self):
        good=streak('p1','e1',10)
        odd=[{},{'id':'bare','status':'completed','date':'2025-01-01'},{**good[0],'id':'self','player2_id':'p1'},{**good[0],'id':'nameless','player2_id':''},
             {**good[0],'id':'listed-event','event_id':['e1']},{**good[0],'id':'numbered-event','event_id':7},{**good[0],'id':'dict-event','event_id':{'id':'e1'}},
             {**good[0],'id':'numbered','player1_id':7,'winner_id':7},{**good[0],'id':'listed','player2_id':['p2']},{**good[0],'id':'stranger','winner_id':'p9'}]
        events=SEASONS+[{},{'id':7,'season':'2020-21'},{'id':'e9','season':2021},{'id':'e8','season':''},{'id':['e1'],'season':'2019-20'}]
        records=record_tables({'matches':good+odd,'events':events})
        self.assertEqual(records['tables']['']['perfect'],[[1,'p1','2024-25',10]])
        # Rows of a usable shape in no season add to the career only.
        self.assertEqual(records['tables']['']['career'],[[1,'p1',13]])
        self.assertEqual(records['ongoing'],'2024-25')
        only=record_tables({'matches':odd,'events':events})
        self.assertEqual(only['tables']['']['career'],[[1,'p1',3]])
        self.assertNotIn('perfect',only['tables'][''])
        self.assertNotIn('ongoing',only)

    def test_the_newest_season_holding_a_result_is_the_one_still_in_play(self):
        events=SEASONS+[{'id':'e3','season':'2026-27','end_date':'2027-06-30'},{'id':'e0','season':'2023-24','end_date':'2099-01-01'}]
        base=streak('p1','e1',10)+streak('p2','e2',10)
        records=record_tables({'matches':base,'events':events})
        # The newest season with a result is marked, an older one is not, whatever any end date says;
        # a season with competitions but no result yet does not take the mark.
        self.assertEqual(records['ongoing'],'2025-26')
        self.assertEqual(json.dumps(record_tables({'matches':base[::-1],'events':events[::-1]})),json.dumps(records))
        # A result in a competition without a season changes nothing.
        self.assertEqual(record_tables({'matches':base+streak('p3','loose',3),'events':events})['ongoing'],'2025-26')
        # Once the next season has a result, the season before it is over.
        ahead=record_tables({'matches':base+[played('first','2026-09-26','p3','p4',event_id='e3')],'events':events})
        self.assertEqual(ahead['ongoing'],'2026-27')
        # No result with a season: no season is marked, and the key is left out.
        self.assertNotIn('ongoing',record_tables({'matches':streak('p1','loose',2),'events':events}))


# Unbeaten league campaigns: the source's league tables (standings), checked against the archive's fixtures.
from build import add_unbeaten_teams, unbeaten_teams

LEAGUE_EVENTS=[{'id':'L1','season':'2023-24','end_date':'2024-04-30'},{'id':'L2','season':'2024-25','end_date':'2025-04-30'},
         {'id':'L3','season':'2025-26','end_date':'2026-05-31'},{'id':'L4','end_date':'2024-04-30'},{'id':'L5','season':'2026-27','end_date':'2027-05-30'}]

def league_standing(event,group,slot,club,wins,losses=0,disqualified=0,as_of='2026-11-20',team=None,category='ΑΝΔΡΕΣ'):
    return {'id':f'ttscore-standing-{group}-{slot}','event_id':event,'group_id':group,'category':category,'slot':slot,
            'club_name':(team or club).upper(),'team_name':team or club.upper(),'club_id':club,'wins':wins,'losses':losses,
            'disqualified':disqualified,'points':2*wins+losses,'as_of':as_of}

def league_fixture(ident,event,group,home,away,score=(4,1),date='2024-03-01',status='completed'):
    return {'id':ident,'event_id':event,'home_club_id':home,'away_club_id':away,'home_score':score[0],'away_score':score[1],
            'date':date,'status':status,'source_url':f'https://app.ttscore.io/tournament_groups_league.php?group={group}&customer=24'}

def league_group(event,group,wins,others=(),date='2024-03-01'):
    """A group's table and the fixtures that tell it: `wins` maps a club to the clubs it beat."""
    table,games,slot=[],[],0
    clubs=sorted({c for c in wins}|{c for beaten in wins.values() for c in beaten}|set(others))
    lost={c:sum(beaten.count(c) for beaten in wins.values()) for c in clubs}
    for club in clubs:
        slot+=1
        table.append(league_standing(event,group,slot,club,len(wins.get(club,[])),lost[club]))
    for club,beaten in sorted(wins.items()):
        games+=[league_fixture(f'f-{event}-{group}-{club}-{i}',event,group,club,other,(4,i%4),date) for i,other in enumerate(beaten)]
    return table,games

def league_data(*leagues,events=LEAGUE_EVENTS,newest='2026-11-22'):
    table=[row for t,_ in leagues for row in t]
    games=[g for _,f in leagues for g in f]+[league_fixture('newest','L9','1','x','y',date=newest)]
    return {'standings':table,'fixtures':games,'events':events}

class UnbeatenTeamTests(unittest.TestCase):
    def test_a_finished_group_lists_its_teams_without_a_defeat_by_wins(self):
        data=league_data(league_group('L1','10',{'a':['b','c','d'],'b':['c'],'c':['d']}),league_group('L2','20',{'e':['f','g'],'f':['g']}))
        self.assertEqual(unbeaten_teams(data),{'':[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',3],[2,'e','E','L2','ΑΝΔΡΕΣ','2024-25',2]],
                                               '2023-24':[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',3]],'2024-25':[[1,'e','E','L2','ΑΝΔΡΕΣ','2024-25',2]]})

    def test_a_group_is_finished_only_when_the_archive_and_the_table_reach_past_its_end(self):
        group=league_group('L1','10',{'a':['b','c']})
        self.assertTrue(unbeaten_teams(league_data(group,newest='2024-04-30')))
        # The archive's newest fixture is before the competition's end date: the group may still be playing.
        self.assertEqual(unbeaten_teams(league_data(group,newest='2024-04-29')),{})
        # The table was read on or before the end date, so it may not be the final one.
        for read in ('2024-04-30','2024-01-01'):
            early=[{**row,'as_of':read} if row['club_id']=='c' else row for row in group[0]]
            self.assertEqual(unbeaten_teams(league_data((early,group[1]))),{},read)
        # A competition with no usable end date is never finished.
        for end in (None,'','2024-4-30','soon',20240430):
            events=[{**LEAGUE_EVENTS[0],'end_date':end}]
            self.assertEqual(unbeaten_teams(league_data(group,events=events)),{},end)
        # The current season, still to end, lists nothing however its table reads today.
        self.assertEqual(unbeaten_teams(league_data(league_group('L5','50',{'a':['b','c']},date='2026-11-01'))),{})

    def test_a_defeat_or_a_disq_keeps_a_team_out(self):
        beaten=league_group('L1','10',{'a':['b','c'],'b':['a']})
        self.assertEqual(unbeaten_teams(league_data(beaten)),{})
        table,games=league_group('L1','10',{'a':['b','c'],'d':['b']})
        disq=[{**row,'disqualified':1} if row['club_id']=='a' else row for row in table]
        self.assertEqual([r[1] for r in unbeaten_teams(league_data((disq,games)))['']],['d'])
        # A row without a win is no campaign.
        self.assertEqual(unbeaten_teams(league_data(league_group('L1','10',{},others=['a','b']))),{})

    def test_a_row_the_fixtures_do_not_bear_out_is_left_out(self):
        table,games=league_group('L1','10',{'a':['b','c','d'],'e':['b']})
        listed=lambda table,games:[r[1] for r in unbeaten_teams(league_data((table,games))).get('',[])]
        self.assertEqual(listed(table,games),['a','e'])
        # More wins in the table than in the archive, or fewer.
        self.assertEqual(listed([{**r,'wins':4} if r['club_id']=='a' else r for r in table],games),['e'])
        self.assertEqual(listed(table,games+[league_fixture('extra','L1','10','a','b')]),['e'])
        # A fixture the archive holds as lost or drawn, unfinished or unreadable.
        for odd in ({'home_score':1,'away_score':4},{'home_score':2,'away_score':2},{'status':'scheduled'},{'home_score':None},{'away_score':'1'},{'home_score':True}):
            self.assertEqual(listed(table,[{**g,**odd} if g['id']=='f-L1-10-a-0' else g for g in games]),['e'],odd)
        # No fixture at all in the group, or only fixtures of the same group number in another competition.
        self.assertEqual(listed(table,[g for g in games if g['home_club_id']!='a']),['e'])
        self.assertEqual(listed(table,[{**g,'event_id':'L2'} if g['home_club_id']=='a' else g for g in games]),['e'])
        # Fixtures carry clubs, not teams: a club with two teams in the group cannot be checked.
        twice=table+[league_standing('L1','10',9,'a',0,4,team='A B')]
        self.assertEqual(listed(twice,games),['e'])

    def test_ties_share_a_place_and_a_tie_is_listed_whole_or_not_at_all(self):
        groups=[league_group('L1',str(10+i),{f'c{i}':[f'x{i}',f'y{i}']}) for i in range(5)]+[league_group('L2','99',{'top':['u','v','w']})]
        lists=unbeaten_teams(league_data(*groups),rows=3,cap=4)
        self.assertEqual(lists[''],[[1,'top','TOP','L2','ΑΝΔΡΕΣ','2024-25',3]])
        lists=unbeaten_teams(league_data(*groups),rows=3,cap=6)
        self.assertEqual([r[:2] for r in lists['']],[[1,'top'],[2,'c0'],[2,'c1'],[2,'c2'],[2,'c3'],[2,'c4']])
        self.assertEqual(lists['2023-24'],[[1,f'c{i}',f'C{i}','L1','ΑΝΔΡΕΣ','2023-24',2] for i in range(5)])

    def test_a_competition_without_a_season_counts_for_the_whole_archive_only(self):
        lists=unbeaten_teams(league_data(league_group('L4','40',{'a':['b']})))
        self.assertEqual(lists,{'':[[1,'a','A','L4','ΑΝΔΡΕΣ','',1]]})

    def test_the_order_of_the_input_changes_nothing(self):
        groups=[league_group('L1',str(10+i),{f'c{i}':[f'x{i}'] if i%2 else [f'x{i}',f'y{i}']}) for i in range(6)]
        groups+=[league_group('L2',str(20+i),{f'd{i}':[f'z{i}',f'w{i}']}) for i in range(3)]
        data=league_data(*groups)
        straight=json.dumps(unbeaten_teams(data))
        flipped={kind:rows[::-1] for kind,rows in data.items()}
        self.assertEqual(json.dumps(unbeaten_teams(flipped)),straight)
        # Within a tie the newer season comes first, then each group in its order.
        self.assertEqual([r[1] for r in json.loads(straight)['']],['d0','d1','d2','c0','c2','c4','c1','c3','c5'])

    def test_rows_that_do_not_fit_are_left_out_without_raising(self):
        self.assertEqual(unbeaten_teams({}),{})
        self.assertEqual(unbeaten_teams({'standings':[],'fixtures':[],'events':[]}),{})
        table,games=league_group('L1','10',{'a':['b','c']})
        good=table[0]
        odd=[{},None,'row',7,{**good,'event_id':None},{**good,'event_id':'nowhere'},{**good,'group_id':'1x'},{**good,'group_id':10},
             {**good,'group_id':'١٠'},{**good,'club_id':''},{**good,'club_id':None},{**good,'team_name':''},{**good,'category':None},
             {**good,'wins':'2'},{**good,'wins':True},{**good,'wins':2.0},{**good,'losses':None},{**good,'losses':False},{**good,'disqualified':'0'}]
        for row in odd:
            data=league_data(([row,*table[1:]],games))
            self.assertEqual(unbeaten_teams(data),{},row)
        strange=[None,{},'f',{**games[0],'source_url':None},{**games[0],'source_url':7},{**games[0],'id':'g9','event_id':None},
                 {**games[0],'id':'g8','date':None,'home_club_id':None}]
        lists=unbeaten_teams({'standings':table+[None,'row'],'fixtures':games+strange+[league_fixture('newest','L9','1','x','y',date='2026-11-22')],
                              'events':LEAGUE_EVENTS+[None,{},{'id':7}]})
        self.assertEqual(lists[''],[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',2]])

    def test_the_records_gain_the_list_and_a_season_with_no_other_list_gains_a_page(self):
        data=league_data(league_group('L1','10',{'a':['b']}),league_group('L3','30',{'c':['d']},date='2026-05-01'))
        self.assertIsNone(add_unbeaten_teams(None,{}))
        singles={'format':'records-v1','seasons':['2024-25'],'tables':{'':{'wins':[[1,'p1','2024-25',3]]},'2024-25':{'wins':[[1,'p1','2024-25',3]]}}}
        self.assertIs(add_unbeaten_teams(singles,{}),singles)
        merged=add_unbeaten_teams(singles,data)
        self.assertEqual(merged['seasons'],['2025-26','2024-25','2023-24'])
        self.assertEqual(list(merged['tables']),['','2025-26','2024-25','2023-24'])
        self.assertEqual(merged['tables']['2024-25'],{'wins':[[1,'p1','2024-25',3]]})
        self.assertEqual(merged['tables']['']['unbeaten_teams'],[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',1],[1,'c','C','L3','ΑΝΔΡΕΣ','2025-26',1]][::-1])
        self.assertEqual(merged['format'],'records-v1')
        # The singles' records are left as they were.
        self.assertEqual(singles['seasons'],['2024-25'])
        self.assertNotIn('unbeaten_teams',singles['tables'][''])
        # Without any singles, the league tables alone give the page.
        alone=add_unbeaten_teams(None,data)
        self.assertEqual(alone,{'format':'records-v1','seasons':['2025-26','2023-24'],
                                'tables':{'':{'unbeaten_teams':merged['tables']['']['unbeaten_teams']},
                                          '2025-26':{'unbeaten_teams':[[1,'c','C','L3','ΑΝΔΡΕΣ','2025-26',1]]},
                                          '2023-24':{'unbeaten_teams':[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',1]]}}})

    def test_the_build_carries_the_list_to_both_pages(self):
        from unittest import mock
        table,games=league_group('L1','10',{'a':['b','c']})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            catalog={'matches':[],'doubles':[],'fixtures':games+[league_fixture('newest','L1','11','b','c',date='2024-05-02')],'players':[],'events':LEAGUE_EVENTS[:1],'meta':{},
                     'clubs':[{'id':c,'name':c.upper()} for c in 'abc']}
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            with mock.patch('build.standings.load',return_value={'rows':table,'manifest':{},'sha256':'0'*64,'inputs':[]}):
                portable=read(build_site(root))
            hosted=read((root/'dist'/'index.html').read_text())
            self.assertEqual(portable['records'],{'format':'records-v1','seasons':['2023-24'],
                'tables':{'':{'unbeaten_teams':[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',2]]},'2023-24':{'unbeaten_teams':[[1,'a','A','L1','ΑΝΔΡΕΣ','2023-24',2]]}}})
            paths=hosted['meta']['partitions']['records']
            self.assertEqual(list(paths),['','2023-24'])
            self.assertEqual(json.loads((root/'dist'/paths['']).read_text())['records'],portable['records'])

def position(player,category,date,rank):
    return {'id':f'r-{date}-{category}-{player}','player_id':player,'category':category,'date':date,'rank':rank,'points':1.0,'source_url':'https://app.ttscore.io/test'}

def single(ident,date,first,second,status='completed'):
    return {'id':ident,'event_id':'e1','date':date,'player1_id':first,'player2_id':second,'winner_id':first,'status':status}

def ranked_catalog():
    # Synthetic: "Men" holds three players and "Boys" two of them, as senior lists hold their juniors.
    rankings=[position('p1','Men','2025-01-01',5),position('p2','Men','2025-01-01',9),position('p3','Men','2025-01-01',7),
              position('p1','Boys','2025-01-01',1),position('p2','Boys','2025-01-01',2),position('w1','Women','2025-01-01',3),
              position('p1','Men','2025-03-01',4),position('p2','Men','2025-03-01',10)]
    matches=[single('early','2024-12-31','p1','p2'),single('feb','2025-02-28','p1','p2'),single('mar','2025-03-01','p2','p1'),
             single('one','2025-01-15','px','p1'),single('none','2025-01-15','px','py'),single('mixed','2025-01-15','p1','w1'),
             single('walkover','2025-01-15','p1','p2',status='walkover')]
    return {'rankings':rankings,'matches':matches,'doubles':[],'fixtures':[],'players':[],'clubs':[],'events':[],'meta':{}}

class JourneyInputTests(unittest.TestCase):
    """The journey panel on a profile is computed in the page from the athlete's own
    file. The build adds nothing for it, so this holds the build to what the panel reads."""
    def test_a_player_file_carries_every_list_and_whole_match_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            def listed(category,date,club):
                return {'id':f'r-{category}-{date}','player_id':'p1','category':category,'date':date,'rank':3,'points':10.0,
                        'club_id':club,'source_id':'s','source_url':'https://example.org/r'}
            rankings=[listed('Men','2025-01-01','c1'),listed('Boys','2025-01-01','c1'),listed('Men','2025-03-01','c2')]
            match={'id':'m1','event_id':'e1','date':'2025-02-01','player1_id':'p1','player2_id':'p2','club1_id':'c1','club2_id':'c9',
                   'winner_id':'p1','status':'completed'}
            event={'id':'e1','name':'Open','season':'2024-25','source_url':'https://example.org/e','source_id':'x'}
            data={'rankings':rankings,'matches':[match],'doubles':[],'fixtures':[],'players':[],'clubs':[],'events':[event],'meta':{}}
            (root/'data'/'catalog.json').write_text(json.dumps(data))
            build_site(root)
            hosted=json.loads(re.search(r'id="site-data">(.*?)</script>',(root/'dist'/'index.html').read_text(),re.S)[1])
            own=json.loads((root/'dist'/hosted['meta']['partitions']['player']['p1']).read_text())
            # Every list the athlete is in, each with its date, category and club: not the newest alone.
            packed=own['rankings']
            self.assertEqual(sorted((packed['snapshots'][s][0],packed['snapshots'][s][1],packed['clubs'][club]) for s,_,_,_,club,*_ in packed['rows']),
                             [('2025-01-01','Boys','c1'),('2025-01-01','Men','c1'),('2025-03-01','Men','c2')])
            # The match row whole, with the clubs of its sheet; its season comes from the page's own events.
            self.assertEqual(own['matches'],[match])
            self.assertEqual([e['season'] for e in hosted['events']],['2024-25'])
            # The page itself keeps each category's newest list, and knows every list date of the archive.
            self.assertEqual(sorted(hosted['rankings']['snapshots'][s][:2] for s,*_ in hosted['rankings']['rows']),[['2025-01-01','Boys'],['2025-03-01','Men']])
            self.assertEqual(hosted['meta']['ranking_dates'],{'Boys':['2025-01-01'],'Men':['2025-03-01','2025-01-01']})


class RankingMoveTests(unittest.TestCase):
    def rows(self):
        def row(player, category, date, rank):
            return {'id': f'{player}-{category}-{date}', 'player_id': player, 'category': category, 'date': date, 'rank': rank,
                    'points': 1.0, 'club_id': '', 'source_id': 's', 'source_url': 'u'}
        return [row('a', 'Men', '2026-08-01', 1), row('b', 'Men', '2026-08-01', 2),
                row('a', 'Men', '2026-10-01', 2), row('b', 'Men', '2026-10-01', 1), row('c', 'Men', '2026-10-01', 3),
                row('a', 'Men', '2026-10-30', 2), row('c', 'Men', '2026-10-30', 1),
                row('a', 'Boys', '2026-10-30', 4)]  # another category is never compared with Men

    def test_each_row_gets_its_place_in_the_category_previous_list(self):
        moved = {r['id']: r['previous_rank'] for r in ranking_moves(self.rows())}
        self.assertEqual(moved, {'a-Men-2026-08-01': None, 'b-Men-2026-08-01': None,   # the first list has nothing to compare
                                 'a-Men-2026-10-01': 1, 'b-Men-2026-10-01': 2, 'c-Men-2026-10-01': 0,  # c is new
                                 'a-Men-2026-10-30': 2, 'c-Men-2026-10-30': 3,  # the list just before, not the first one
                                 'a-Boys-2026-10-30': None})

    def test_packed_rows_carry_the_previous_rank_only_when_there_is_one(self):
        packed = pack_rankings(ranking_moves(self.rows()))
        self.assertEqual([len(r) for r in packed['rows']], [5, 5, 6, 6, 6, 6, 6, 5])
        self.assertEqual(packed['rows'][4][5], 0)


class RankingCurveInputTests(unittest.TestCase):
    """The ranking-curves page (#curves) adds nothing to the build. It reads two things the hosted site
    already carries, and these tests hold them in place: every athlete's own file has their whole ranking
    history, and the page lists every published date of every category."""
    def built(self,catalog):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            build_site(root)
            hosted=json.loads(re.search(r'id="site-data">(.*?)</script>',(root/'dist'/'index.html').read_text(),re.S)[1])
            files={ident:json.loads((root/'dist'/path).read_text()) for ident,path in hosted['meta']['partitions']['player'].items()}
            return hosted,files
    @staticmethod
    def rows(packed):
        return sorted((packed['snapshots'][s][0],packed['snapshots'][s][1],player,rank) for s,player,rank,*_ in packed['rows'])
    def test_each_athletes_file_carries_their_whole_ranking_history_and_nobody_elses(self):
        hosted,files=self.built(ranked_catalog())
        self.assertEqual(self.rows(files['p1']['rankings']),[('2025-01-01','Boys','p1',1),('2025-01-01','Men','p1',5),('2025-03-01','Men','p1',4)])
        # p3 left the Men list after January: the page itself no longer holds the row, the file does.
        self.assertEqual(self.rows(files['p3']['rankings']),[('2025-01-01','Men','p3',7)])
        self.assertNotIn('p3',{player for _,_,player,_ in self.rows(hosted['rankings'])})
        # An athlete with matches and no ranking has a file with no ranking rows, not a missing key.
        self.assertEqual(files['px']['rankings']['rows'],[])
    def test_the_hosted_page_lists_every_published_date_of_every_category(self):
        hosted,_=self.built(ranked_catalog())
        self.assertEqual(hosted['meta']['ranking_dates'],{'Boys':['2025-01-01'],'Men':['2025-03-01','2025-01-01'],'Women':['2025-01-01']})
        # Inline, the page holds each category's newest list only.
        self.assertEqual({(date,category) for date,category,_,_ in self.rows(hosted['rankings'])},{('2025-03-01','Men'),('2025-01-01','Boys'),('2025-01-01','Women')})


class MatchRankTests(unittest.TestCase):
    def test_positions_come_from_the_ranking_in_force_on_the_match_day(self):
        context=match_ranks(ranked_catalog())
        self.assertEqual(context,{
            'feb':('2025-01-01','Men',5,9),   # latest snapshot before the match; widest shared list, not "Boys"
            'mar':('2025-03-01','Men',10,4),  # a snapshot published on the day counts; order follows player1/player2
            'one':('2025-01-01','Men',None,5)})  # only one player ranked: the other side stays empty
        for absent,reason in (('early','before the first snapshot'),('none','nobody ranked'),('mixed','no list in common'),('walkover','not completed')):
            self.assertNotIn(absent,context,reason)
        self.assertEqual(match_ranks({'matches':ranked_catalog()['matches']}),{})
    def test_pack_stores_dates_and_categories_once(self):
        context=match_ranks(ranked_catalog())
        self.assertEqual(pack_match_ranks(context),{'format':'match-ranks-v1','dates':['2025-01-01','2025-03-01'],'categories':['Men'],
            'rows':{'feb':[0,0,5,9],'mar':[1,0,10,4],'one':[0,0,None,5]}})
        self.assertEqual(pack_match_ranks(context,['mar','unknown']),{'format':'match-ranks-v1','dates':['2025-03-01'],'categories':['Men'],'rows':{'mar':[0,0,10,4]}})
    def test_player_files_carry_only_their_own_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            (root/'data'/'catalog.json').write_text(json.dumps(ranked_catalog()))
            portable=build_site(root)
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            hosted=read((root/'dist'/'index.html').read_text())
            self.assertEqual(sorted(read(portable)['match_ranks']['rows']),['feb','mar','one'])
            self.assertNotIn('match_ranks',hosted)
            part=lambda kind,ident:json.loads((root/'dist'/hosted['meta']['partitions'][kind][ident]).read_text())
            self.assertEqual(sorted(part('player','p1')['match_ranks']['rows']),['feb','mar','one'])
            self.assertEqual(part('player','px')['match_ranks']['rows'],{'one':[0,0,None,5]})
            self.assertNotIn('match_ranks',part('player','py'))
            self.assertNotIn('match_ranks',part('event','e1'))
            self.assertEqual(portable,build_site(root))


def team_single(ident,event,first,second,winner,fixture='f1',status='completed'):
    return {'id':ident,'event_id':event,'date':'2026-01-01','player1_id':first,'player2_id':second,'club1_id':'c1','club2_id':'c2',
            'winner_id':winner,'fixture_id':fixture,'status':status}

class ClubPlayerTests(unittest.TestCase):
    def matches(self):
        return [team_single('m1','e1','p1','p2','p1'),team_single('m2','e1','p1','p3','p3'),team_single('m3','e2','p1','p2','p1'),
                team_single('m4','e1','p1','p2','p1',fixture=''),          # individual event: no team fixture
                team_single('m5','e1','p1','p2','p1',status='walkover')]   # not completed
    def test_counts_completed_team_singles_per_club_event_and_player(self):
        self.assertEqual(club_players({'matches':self.matches()}),
            {'c1':[['e1','p1',2,1],['e2','p1',1,1]],'c2':[['e1','p2',1,0],['e1','p3',1,1],['e2','p2',1,0]]})
        self.assertEqual(club_players({}),{})
    def test_each_club_file_carries_only_its_own_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            fixture={'id':'f1','event_id':'e1','home_club_id':'c1','away_club_id':'c2'}
            (root/'data'/'catalog.json').write_text(json.dumps({'matches':self.matches(),'doubles':[],'fixtures':[fixture],'meta':{}}))
            portable=build_site(root)
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            hosted=read((root/'dist'/'index.html').read_text())
            self.assertEqual(sorted(read(portable)['club_players']),['c1','c2'])
            self.assertNotIn('club_players',hosted)
            part=lambda ident:json.loads((root/'dist'/hosted['meta']['partitions']['club'][ident]).read_text())
            self.assertEqual(part('c1')['club_players'],{'c1':[['e1','p1',2,1],['e2','p1',1,1]]})
            self.assertEqual(part('c2')['fixtures'],[fixture])
            self.assertEqual(portable,build_site(root))

# Reigns at number one on the records page: consecutive lists of one category with the athlete first.
from build import ranking_reigns, with_record

def first_on(player,category,dates,rank=1):
    return [position(player,category,date,rank) for date in dates]

class ReignTests(unittest.TestCase):
    MONTHS=[f'2025-{m:02d}-01' for m in range(1,13)]

    def test_a_reign_is_counted_in_consecutive_lists_of_its_category(self):
        d=self.MONTHS
        rows=(first_on('a','Men',d[0:3])+first_on('b','Men',d[3:4])+first_on('a','Men',d[4:6])
              +first_on('b','Men',d[0:3],rank=2)+first_on('a','Men',d[3:4],rank=2))
        # Lists come out unevenly: two lists a day apart and one a year later are three lists.
        rows+=first_on('c','Boys',['2024-01-01','2024-01-02','2025-01-02'])
        self.assertEqual(ranking_reigns({'rankings':rows}),
                         [[1,'a','Men',3,d[0],d[2],False],[1,'c','Boys',3,'2024-01-01','2025-01-02',True],[3,'b','Men',1,d[3],d[3],False]])

    def test_a_list_without_the_athlete_first_breaks_the_reign(self):
        d=self.MONTHS
        rows=first_on('a','Men',d[0:2]+d[3:5])
        # Nobody is first on the third list: only a second place is known, so a's reign stops there.
        rows.append(position('x','Men',d[2],2))
        self.assertEqual(ranking_reigns({'rankings':rows}),[[1,'a','Men',2,d[3],d[4],True]])
        # A row that cannot say who is first still makes its date a list of the category.
        for odd in ({'rank':'1'},{'rank':None},{'player_id':''},{'player_id':7}):
            gap=first_on('a','Men',d[0:2]+d[3:5])+[{**position('a','Men',d[2],1),**odd}]
            self.assertEqual(ranking_reigns({'rankings':gap}),[[1,'a','Men',2,d[3],d[4],True]],odd)
        # A date of another category is not a list of this one.
        other=first_on('a','Men',d[0:2])+first_on('z','Women',d[0:3])
        self.assertEqual(ranking_reigns({'rankings':other}),[[1,'z','Women',3,d[0],d[2],True],[2,'a','Men',2,d[0],d[1],True]])

    def test_still_marks_a_reign_that_reaches_its_own_categorys_newest_list(self):
        d=self.MONTHS
        rows=first_on('a','Men',d[0:4])+first_on('b','Men',d[4:5])+first_on('g','Girls',d[0:2])
        self.assertEqual([r[1:3]+r[6:] for r in ranking_reigns({'rankings':rows})],[['a','Men',False],['g','Girls',True],['b','Men',True]])

    def test_each_athlete_is_listed_once_per_category_with_the_longest_reign_there(self):
        d=self.MONTHS
        rows=first_on('a','Men',d[0:2])+first_on('b','Men',d[2:3])+first_on('a','Men',d[3:5])+first_on('b','Men',d[5:6])+first_on('a','Men',d[6:7])
        rows+=first_on('a','Boys',d[0:7])
        # Of two reigns as long, the newer one is listed; a's reign in Boys is another row.
        self.assertEqual(ranking_reigns({'rankings':rows}),
                         [[1,'a','Boys',7,d[0],d[6],True],[2,'a','Men',2,d[3],d[4],False],[3,'b','Men',1,d[5],d[5],False]])

    def test_athletes_level_at_first_both_hold_it_and_ties_share_a_place(self):
        d=self.MONTHS
        rows=first_on('a','Men',d[0:3])+first_on('b','Men',d[1:3])+first_on('c','Women',d[0:2])
        self.assertEqual(ranking_reigns({'rankings':rows}),[[1,'a','Men',3,d[0],d[2],True],[2,'b','Men',2,d[1],d[2],True],[2,'c','Women',2,d[0],d[1],True]])
        # A tie that would carry the list past its cap is left out whole.
        many=[row for i in range(5) for row in first_on(f'p{i}',f'C{i}',d[0:2])]+first_on('top','Men',d[0:3])
        self.assertEqual(ranking_reigns({'rankings':many},rows=3,cap=4),[[1,'top','Men',3,d[0],d[2],True]])
        self.assertEqual(len(ranking_reigns({'rankings':many},rows=3,cap=6)),6)

    def test_a_row_given_twice_counts_once_and_any_order_gives_the_same_list(self):
        import random
        d=self.MONTHS
        rows=first_on('a','Men',d[0:4])+first_on('b','Men',d[4:6])+first_on('b','Men',d[0:4],rank=2)+first_on('c','Boys',d[0:5])
        once=ranking_reigns({'rankings':rows})
        # The same list in the history and in the current file, and a duplicate that disagrees: first wins.
        twice=rows+first_on('a','Men',d[0:4])+[position('b','Men',d[4],3),position('c','Boys',d[2],4)]
        self.assertEqual(ranking_reigns({'rankings':twice}),once)
        shuffler=random.Random(7)
        for _ in range(5):
            shuffler.shuffle(twice)
            self.assertEqual(json.dumps(ranking_reigns({'rankings':twice}),ensure_ascii=False),json.dumps(once,ensure_ascii=False))

    def test_rows_that_do_not_fit_are_left_out_without_raising(self):
        d=self.MONTHS
        good=first_on('a','Men',d[0:2])
        odd=[None,'row',7,[],{},{'rank':1},{**good[0],'category':''},{**good[0],'category':None},{**good[0],'date':'2025-1-1'},
             {**good[0],'date':None},{**good[0],'date':'٢٠٢٥-٠١-٠١'},{**good[0],'player_id':['a']},{**good[0],'rank':True},
             {**good[0],'rank':1.0},{**good[0],'rank':0},{**good[0],'rank':-1}]
        for row in odd:
            self.assertEqual(ranking_reigns({'rankings':[row]}),[],row)
        self.assertEqual(ranking_reigns({'rankings':odd+good}),[[1,'a','Men',2,d[0],d[1],True]])
        for data in ({},{'rankings':None},{'rankings':[]}):
            self.assertEqual(ranking_reigns(data),[])

    def test_the_reigns_reach_the_records_file_even_when_no_other_list_has_a_row(self):
        self.assertIsNone(with_record(None,'reigns',[]))
        tables={'format':'records-v1','seasons':[],'tables':{'':{'deciders':[[1,'p1',1]]}}}
        self.assertIs(with_record(tables,'reigns',[]),tables)
        self.assertEqual(with_record(tables,'reigns',[[1,'a','Men',2,'2025-01-01','2025-02-01',True]]),
                         {**tables,'reigns':[[1,'a','Men',2,'2025-01-01','2025-02-01',True]]})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            catalog={'matches':[],'doubles':[],'fixtures':[],'players':[],'clubs':[],'events':[],'meta':{},
                     'rankings':first_on('a','Men',self.MONTHS[0:3])+first_on('b','Men',self.MONTHS[3:4])}
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            portable=read(build_site(root))['records']
            expected={'format':'records-v1','seasons':[],'tables':{'':{}},
                      'reigns':[[1,'a','Men',3,'2025-01-01','2025-03-01',False],[2,'b','Men',1,'2025-04-01','2025-04-01',True]]}
            self.assertEqual(portable,expected)
            hosted=read((root/'dist'/'index.html').read_text())
            self.assertNotIn('records',hosted)
            paths=hosted['meta']['partitions']['records']
            self.assertEqual(list(paths),[''])
            self.assertEqual(json.loads((root/'dist'/paths['']).read_text())['records'],expected)



from build import NUMBERS_MIN_GAMES, archive_numbers

def scored(ident,games,event='e1',first='p1',second='p2',**extra):
    """A completed single whose score and winner follow from its game list."""
    won=[sum(a>b for a,b in games),sum(b>a for a,b in games)]
    return {'id':ident,'event_id':event,'date':'2025-01-10','player1_id':first,'player2_id':second,'status':'completed','best_of':5,
            'score1':won[0],'score2':won[1],'winner_id':first if won[0]>won[1] else second,'games':games,**extra}

STRAIGHT=[[11,5],[11,7],[11,9]]             # 3-0: 54 points, no game past 10-10, 2-0 after two games
FOUR=[[11,9],[9,11],[12,10],[11,4]]         # 3-1: 77 points, one game past 10-10, never 2-0
TURNED=[[9,11],[9,11],[11,9],[11,9],[11,9]] # 3-2 from 0-2 down: 100 points
DECIDER=[[11,9],[11,9],[9,11],[9,11],[14,12]]  # 3-2 kept from 2-0 up: 106 points, one game past 10-10

class ArchiveNumberTests(unittest.TestCase):
    """The records page's "archive in numbers" (archive_numbers): counts with no names."""
    def numbers(self,matches,events=SEASONS,**limits):
        return archive_numbers({'matches':matches,'events':events},**{'min_games':1,'min_matches':1,**limits})

    def test_games_points_and_results_are_counted(self):
        numbers=self.numbers([scored('a',STRAIGHT),scored('b',FOUR),scored('c',TURNED,first='p3'),scored('d',DECIDER,second='p4')])
        # Three of the four stood at 2-0 after two games (a 3-0 too); one of those was turned around.
        self.assertEqual(numbers,{'':{'games':17,'points':337,'past_ten':2,'best_of_five':[1,1,2],'from_two_down':[1,3]},
                                  '2024-25':{'games':17,'points':337,'past_ten':2,'best_of_five':[1,1,2],'from_two_down':[1,3]}})
        # Either side may be the one that came back.
        flipped=self.numbers([scored('c',[[b,a] for a,b in TURNED])])['']
        self.assertEqual((flipped['best_of_five'],flipped['from_two_down']),([0,0,1],[1,1]))
        # A best of seven counts its games but stands in no best-of-five figure, and a figure over no match is left out.
        seven=self.numbers([scored('s',[[11,1]]*4,best_of=7)])['']
        self.assertEqual(seven,{'games':4,'points':48,'past_ten':0})
        # No best_of is a best of five, as elsewhere in the build.
        self.assertEqual(self.numbers([scored('n',STRAIGHT,best_of=None)])['']['best_of_five'],[1,0,0])

    def test_a_game_above_fifty_points_is_a_typing_error_its_match_still_counts(self):
        typo=[[11,3],[11,2],[85,83]]  # one sheet reads 83-85
        numbers=self.numbers([scored('t',typo),scored('a',STRAIGHT)])['']
        self.assertEqual((numbers['games'],numbers['points'],numbers['past_ten']),(5,81,0))
        self.assertEqual(numbers['best_of_five'],[2,0,0])
        # The digest's rule: up to DIGEST_GAME_LIMIT a long game stands.
        self.assertEqual(self.numbers([scored('l',[[11,3],[11,2],[50,48]])])['']['past_ten'],1)
        # A typing error in the first two games still tells who won them.
        turned=self.numbers([scored('u',[[9,11],[83,85],[11,9],[11,9],[11,9]])])['']
        self.assertEqual((turned['games'],turned['from_two_down']),(4,[1,1]))

    def test_the_parts_add_up_to_the_whole(self):
        games=[STRAIGHT,FOUR,TURNED,DECIDER,[[11,9]]*3,[[9,11],[11,9],[11,9],[11,13],[11,6]]]
        matches=[scored(f'm{i}',[list(g) if i%3 else [g[1],g[0]] for g in games[i%len(games)]],event=f'e{1+i%2}') for i in range(60)]
        numbers=self.numbers(matches)
        self.assertEqual(list(numbers),['','2025-26','2024-25'])
        for scope,row in numbers.items():
            # Every match here is a best of five, so its results are all of them, and a turn-around is a 3-2.
            self.assertEqual(sum(row['best_of_five']),60 if not scope else 30,scope)
            self.assertLessEqual(row['from_two_down'][0],min(row['from_two_down'][1],row['best_of_five'][2]),scope)
            self.assertLessEqual(row['past_ten'],row['games'],scope)
        # The seasons split the whole archive between them.
        for key in ('games','points','past_ten'):
            self.assertEqual(numbers[''][key],numbers['2025-26'][key]+numbers['2024-25'][key],key)
        for key in ('best_of_five','from_two_down'):
            self.assertEqual(numbers[''][key],[a+b for a,b in zip(numbers['2025-26'][key],numbers['2024-25'][key])],key)

    def test_an_empty_or_small_scope_gives_no_figures(self):
        self.assertIsNone(archive_numbers({}))
        self.assertIsNone(archive_numbers({'matches':[],'events':[]}))
        # Nothing that can be counted.
        self.assertIsNone(self.numbers([scored('a',STRAIGHT,status='walkover'),{**scored('b',STRAIGHT),'games':[]}]))
        # Too few games: no scope at all, rather than shares of a handful.
        few=[scored(f'm{i}',STRAIGHT) for i in range(5)]
        self.assertIsNone(archive_numbers({'matches':few,'events':SEASONS}))
        self.assertGreater(NUMBERS_MIN_GAMES,15)
        self.assertIsNone(self.numbers(few,min_games=16))
        self.assertEqual(set(self.numbers(few,min_games=15)),{'','2024-25'})
        # A season too small is left out while the whole archive is given.
        mixed=few+[scored(f'n{i}',STRAIGHT,event='e2') for i in range(2)]
        self.assertEqual(list(self.numbers(mixed,min_games=15)),['','2024-25'])
        # A best-of-five figure over too few matches is left out, and the rest stays.
        sparse=self.numbers([scored(f'f{i}',FOUR) for i in range(5)]+[scored('t',TURNED)],min_matches=6)['']
        self.assertEqual(sparse,{'games':25,'points':485,'past_ten':5,'best_of_five':[0,5,1]})
        self.assertNotIn('best_of_five',self.numbers(few+[scored('s',[[11,1]]*4,best_of=7)],min_matches=6)[''])

    def test_rows_that_do_not_fit_are_left_out_without_raising(self):
        good=[scored('a',STRAIGHT),scored('b',TURNED)]
        expected=self.numbers(good)
        odd=[{**scored('x1',STRAIGHT),'games':None},{**scored('x2',STRAIGHT),'games':'11:5|11:7|11:9'},
             {**scored('x3',STRAIGHT),'games':[[11,5],[11,7],[11]]},{**scored('x4',STRAIGHT),'games':[[11,5],[11,7],['11','9']]},
             {**scored('x5',STRAIGHT),'games':[[11,5],[11,7],[11,11]]},{**scored('x6',STRAIGHT),'games':[[11,5],[11,7],[True,False]]},
             {**scored('x7',STRAIGHT),'games':[[11,5],[11,7],None]},
             # Games that disagree with the score, and a winner who disagrees with it.
             {**scored('x8',STRAIGHT),'score2':1},{**scored('x9',FOUR),'score1':3,'score2':0},{**scored('x10',STRAIGHT),'winner_id':'p2'},
             {**scored('x11',STRAIGHT),'score1':'3'},{**scored('x12',STRAIGHT),'score1':None},{**scored('x13',STRAIGHT),'score1':-3},
             {**scored('x14',STRAIGHT),'winner_id':'p9'},{**scored('x15',STRAIGHT),'player2_id':''},{**scored('x16',STRAIGHT),'player2_id':'p1'},
             {**scored('x17',STRAIGHT),'status':'scheduled'},{'id':'x18'},{}]
        self.assertEqual(self.numbers(odd+good),expected)
        self.assertIsNone(self.numbers(odd))
        # A competition with no season, or none known, counts for the whole archive only.
        loose=self.numbers([scored('l',STRAIGHT,event='loose'),scored('u',STRAIGHT,event='unknown'),scored('n',STRAIGHT,event=None)])
        self.assertEqual(list(loose),[''])
        self.assertEqual(loose['']['games'],9)

    def test_the_same_data_always_give_the_same_figures(self):
        matches=[scored(f'm{i}',[STRAIGHT,FOUR,TURNED,DECIDER][i%4],event=f'e{1+i%2}',first=f'p{i%5}',second=f'q{i%3}') for i in range(40)]
        straight=json.dumps(self.numbers(matches))
        self.assertEqual(json.dumps(self.numbers(matches[::-1],events=SEASONS[::-1])),straight)
        self.assertEqual(json.dumps(self.numbers(matches)),straight)
        # Counts only: whole numbers, never a share worked out in the build.
        for row in json.loads(straight).values():
            for value in row.values():
                for v in value if isinstance(value,list) else [value]:
                    self.assertIs(type(v),int)

    def test_the_figures_travel_with_the_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src',root/'src')
            read=lambda page:json.loads(re.search(r'id="site-data">(.*?)</script>',page,re.S)[1])
            matches=[scored(f'm{i}',[STRAIGHT,FOUR,TURNED,DECIDER][i%4]) for i in range(NUMBERS_MIN_GAMES//3)]
            catalog={'matches':matches,'doubles':[],'fixtures':[],'players':[],'clubs':[],'events':SEASONS,'meta':{}}
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            portable=read(build_site(root))
            numbers=archive_numbers(catalog)
            self.assertEqual(list(numbers),['','2024-25'])
            self.assertEqual(portable['records']['numbers'],numbers)
            self.assertEqual(portable['records']['format'],'records-v1')
            # The hosted page loads them in the one records file, beside the lists; the routes are the lists' own.
            hosted=read((root/'dist'/'index.html').read_text())
            paths=hosted['meta']['partitions']['records']
            self.assertEqual(list(paths),['','2024-25'])
            self.assertEqual(json.loads((root/'dist'/paths['']).read_text())['records'],portable['records'])
            # Too few games for any figure: the lists stand alone, as before.
            catalog['matches']=matches[:30]
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            self.assertNotIn('numbers',read(build_site(root))['records'])


from build import draw_winners, title_places, unfinished_events


def knock(ident, first, second, day='2024-05-01', event='ttscore-1', category='ΑΝΔΡΕΣ', club='c1', **extra):
    """A completed knockout single that `first` won."""
    return {'id': 'ttscore-game-'+str(ident), 'event_id': event, 'category': category, 'phase': 'knockout', 'status': 'completed',
            'date': day, 'player1_id': first, 'player2_id': second, 'winner_id': first, 'club1_id': club, 'club2_id': 'c9',
            'score1': 3, 'score2': 0, **extra}


def draw_data(matches, issues=(), deferred=(), scopes=None, as_of='2026-12-13', events=None):
    coverage = {'issues': list(issues), 'batch': {'as_of': as_of, 'deferred': list(deferred)},
                'events': {ident: {'scope': scope} for ident, scope in (scopes or {}).items()}}
    return {'matches': list(matches), 'events': events if events is not None else [{'id': 'ttscore-1', 'end_date': '2024-05-02'}],
            'meta': {'provenance': {'coverage': coverage}}}


def draw_of_eight(**extra):
    """Eight athletes, every placing played out: `a` wins three rounds and is the only one unbeaten."""
    first = [knock(1, 'a', 'b', **extra), knock(2, 'c', 'd', **extra), knock(3, 'e', 'f', **extra), knock(4, 'g', 'h', **extra)]
    second = [knock(5, 'a', 'c', **extra), knock(6, 'e', 'g', **extra), knock(7, 'b', 'd', **extra), knock(8, 'f', 'h', **extra)]
    last = [knock(9, 'a', 'e', **{'day': '2024-05-02', **extra}), knock(10, 'c', 'g', **{'day': '2024-05-02', **extra})]
    return first+second+last


class DrawWinnerTests(unittest.TestCase):
    def test_the_only_unbeaten_athlete_of_a_complete_draw_is_named_with_the_club_of_the_match_sheets(self):
        self.assertEqual(draw_winners(draw_data(draw_of_eight())), [['ttscore-1', 'ΑΝΔΡΕΣ', 'a', 'c1']])

    def test_rows_are_sorted_by_competition_and_category(self):
        matches = draw_of_eight(category='ΓΥΝΑΙΚΕΣ')+draw_of_eight()+draw_of_eight(event='ttscore-0')
        self.assertEqual([row[:2] for row in draw_winners(draw_data(matches))],
                         [['ttscore-0', 'ΑΝΔΡΕΣ'], ['ttscore-1', 'ΑΝΔΡΕΣ'], ['ttscore-1', 'ΓΥΝΑΙΚΕΣ']])

    def test_two_unbeaten_athletes_name_nobody(self):
        # The final is not in the archive: both finalists are without a defeat.
        matches = [m for m in draw_of_eight() if m['id'] != 'ttscore-game-9']
        self.assertEqual(draw_winners(draw_data(matches)), [])

    def test_a_single_win_names_nobody(self):
        # A semi-final and a final that was never played look like this: the other finalist had a bye.
        self.assertEqual(draw_winners(draw_data([knock(1, 'a', 'b')])), [])
        self.assertEqual(draw_winners(draw_data([knock(1, 'a', 'b')]), wins=1), [['ttscore-1', 'ΑΝΔΡΕΣ', 'a', 'c1']])

    def test_two_wins_are_enough_and_a_fault_the_source_records_in_that_knockout_asks_for_no_more(self):
        four = [knock(1, 'a', 'b'), knock(2, 'c', 'd'), knock(3, 'a', 'c', day='2024-05-02'), knock(4, 'b', 'd', day='2024-05-02')]
        named = [['ttscore-1', 'ΑΝΔΡΕΣ', 'a', 'c1']]
        self.assertEqual(draw_winners(draw_data(four)), named)
        # Such a record is kept for the whole competition and says nothing about this draw's final:
        # of the 55 winners it once held back, none had it in a match that decided the title.
        walkover = {'event': '1', 'phase': 'knockout', 'reason': 'walkover_excluded_from_played_results'}
        for issue in (walkover, {**walkover, 'phase': 'groups'}, {**walkover, 'event': '2'}, 'not an issue', None):
            self.assertEqual(draw_winners(draw_data(four, issues=[issue])), named, issue)
        self.assertEqual(len(draw_winners(draw_data(draw_of_eight(), issues=[walkover]))), 1)
        self.assertEqual(draw_winners(draw_data(four, issues=[walkover]), wins=3), [])

    def test_a_draw_with_too_few_matches_names_nobody(self):
        # Five athletes and three matches: a part of the draw is missing.
        matches = [knock(1, 'a', 'b'), knock(2, 'a', 'c', day='2024-05-02'), knock(3, 'd', 'e')]
        self.assertEqual(draw_winners(draw_data(matches)), [])

    def test_the_unbeaten_athlete_must_have_the_most_wins_and_play_on_the_last_day(self):
        fewer = draw_of_eight()+[knock(11, 'b', 'd', day='2024-05-02'), knock(12, 'b', 'f', day='2024-05-02'), knock(13, 'b', 'h', day='2024-05-02')]
        self.assertEqual(draw_winners(draw_data(fewer)), [])
        earlier = draw_of_eight()+[knock(11, 'c', 'g', day='2024-05-03')]
        self.assertEqual(draw_winners(draw_data(earlier)), [])

    def test_team_sheets_consolation_groups_and_reviewed_fixtures_are_no_draw(self):
        for change in ({'fixture_id': 'f1'}, {'reviewed_fixture': 'f1'}, {'phase': 'consolation'}, {'phase': 'groups'}, {'status': 'scheduled'}):
            self.assertEqual(draw_winners(draw_data(draw_of_eight(**change))), [], change)
        sheets = [{**m, 'id': m['id'].replace('ttscore-game-', 'ttscore-team-game-')} for m in draw_of_eight()]
        self.assertEqual(draw_winners(draw_data(sheets)), [])
        # A team sheet beside a draw neither joins it nor stops it.
        self.assertEqual(len(draw_winners(draw_data(draw_of_eight()+sheets[:1]))), 1)

    def test_a_result_that_cannot_be_read_names_nobody_in_its_draw_only(self):
        other = draw_of_eight(category='ΓΥΝΑΙΚΕΣ')
        for change in ({'winner_id': None}, {'winner_id': 'z'}, {'player2_id': ''}, {'player2_id': 'a'}, {'date': None}, {'date': '01/05/2024'}):
            matches = draw_of_eight()+[{**knock(11, 'a', 'h', day='2024-05-02'), **change}]+other
            self.assertEqual(draw_winners(draw_data(matches)), [['ttscore-1', 'ΓΥΝΑΙΚΕΣ', 'a', 'c1']], change)

    def test_rows_that_are_not_matches_are_passed_over_and_nothing_raises(self):
        matches = draw_of_eight()+[None, 7, 'x', {}, {'phase': 'knockout', 'status': 'completed'}, {**knock(11, 'a', 'b'), 'category': None}]
        self.assertEqual(len(draw_winners(draw_data(matches))), 1)
        for broken in ({}, {'matches': None}, {'matches': 5, 'meta': None}, {'matches': draw_of_eight(), 'meta': {'provenance': 'x'}},
                       {'matches': draw_of_eight(), 'events': [None, 5], 'meta': {'provenance': {'coverage': {'batch': 3, 'issues': 4, 'events': []}}}}):
            self.assertIsInstance(draw_winners(broken), list, broken)

    def test_clubs_that_differ_across_the_winners_match_sheets_give_no_club(self):
        matches = draw_of_eight()
        matches[4] = knock(5, 'a', 'c', club='c2')
        self.assertEqual(draw_winners(draw_data(matches)), [['ttscore-1', 'ΑΝΔΡΕΣ', 'a', '']])
        matches[4] = {**knock(5, 'c', 'a'), 'winner_id': 'a', 'club2_id': 'c1'}
        self.assertEqual(draw_winners(draw_data(matches)), [['ttscore-1', 'ΑΝΔΡΕΣ', 'a', 'c1']])

    def test_a_competition_not_over_at_the_last_check_names_nobody(self):
        matches = draw_of_eight()
        self.assertEqual(draw_winners(draw_data(matches, deferred=[{'event': '1'}])), [])
        self.assertEqual(draw_winners(draw_data(matches, scopes={'1': 'available_results'})), [])
        self.assertEqual(len(draw_winners(draw_data(matches, scopes={'1': 'complete', '2': 'available_results'}))), 1)
        ends_later = [{'id': 'ttscore-1', 'start_date': '2026-12-12', 'end_date': '2026-12-14'}]
        self.assertEqual(draw_winners(draw_data(matches, events=ends_later)), [])
        self.assertEqual(len(draw_winners(draw_data(matches, events=ends_later, as_of='2026-12-14'))), 1)
        self.assertEqual(unfinished_events(draw_data([], deferred=[{'event': '904'}, None], scopes={'867': 'available_results'}, events=ends_later)),
                         {'ttscore-904', 'ttscore-867', 'ttscore-1'})

    def test_most_draws_won_keeps_whole_ties(self):
        rows = [['e1', 'Α', 'a', ''], ['e2', 'Α', 'a', ''], ['e3', 'Α', 'b', ''], ['e4', 'Α', 'c', ''], None, ['e5']]
        self.assertEqual(title_places(rows), [[1, 'a', 2], [2, 'b', 1], [2, 'c', 1]])
        self.assertEqual(title_places(rows, rows=1), [[1, 'a', 2]])
        self.assertEqual(title_places([]), [])
        self.assertEqual(title_places(None), [])

    def test_the_build_carries_the_winners_and_the_list_of_most_draws_won_to_both_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'data').mkdir()
            shutil.copytree(Path(__file__).resolve().parents[1]/'src', root/'src')
            read = lambda page: json.loads(re.search(r'id="site-data">(.*?)</script>', page, re.S)[1])
            matches = [{**m, 'best_of': 5} for m in draw_of_eight()]
            catalog = {'matches': matches, 'doubles': [], 'fixtures': [], 'players': [{'id': p, 'name': p.upper()} for p in 'abcdefgh'],
                       'clubs': [{'id': 'c1', 'name': 'C1'}, {'id': 'c9', 'name': 'C9'}],
                       'events': [{'id': 'ttscore-1', 'name': 'Open', 'season': '2023-24', 'end_date': '2024-05-02'}], 'meta': {}}
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            portable = read(build_site(root))
            hosted = read((root/'dist'/'index.html').read_text())
            self.assertEqual(portable['meta']['winners'], [['ttscore-1', 'ΑΝΔΡΕΣ', 'a', 'c1']])
            # The hosted page holds no matches, so it carries the winners themselves.
            self.assertEqual(hosted['meta']['winners'], portable['meta']['winners'])
            self.assertEqual(portable['records']['titles'], [[1, 'a', 1]])
            self.assertEqual(json.loads((root/'dist'/hosted['meta']['partitions']['records']['']).read_text())['records']['titles'], [[1, 'a', 1]])
            # Without the final two athletes are unbeaten: no winner is named and neither key is written.
            catalog['matches'] = matches[:8]
            (root/'data'/'catalog.json').write_text(json.dumps(catalog))
            again = read(build_site(root))
            self.assertNotIn('winners', again['meta'])
            self.assertNotIn('titles', again.get('records', {}))
