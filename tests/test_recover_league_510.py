import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'tests'))  # the shared fixtures
import recover_league_510 as league  # noqa: E402
from offline_recovery import Archive, person, schedule  # noqa: E402


class RegisteredLeague(unittest.TestCase):
    def test_scope_and_identity(self):
        blob = league.SCOPE.read_bytes()
        self.assertEqual(hashlib.sha256(blob).hexdigest(), league.PIN)
        spec = json.loads(blob)
        self.assertEqual(spec['event'],'510')
        self.assertEqual(spec['group'],'138690')
        self.assertEqual(len(set(spec['matches'])),6)
        self.assertEqual(len(set(spec['excluded_walkovers'])),4)
        self.assertFalse(set(spec['matches']) & set(spec['excluded_walkovers']))
        self.assertEqual(len(set(spec['players'])),4)
        self.assertTrue(all(x.startswith('httf-') for x in spec['players']))
        self.assertEqual(len(spec['evidence']),6)

    def test_missing_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(league.DataError,'evidence'):
                league.sources(Path(d),json.loads(league.SCOPE.read_bytes()),{})

    def test_only_new_destination(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for out in (p,p/'base'/'sub',p/'capture'/'sub',ROOT/'imports'/'other'):
                with self.assertRaisesRegex(league.DataError,'new staging'):
                    league.recover(p/'base',p/'capture',out)


class LeagueRecoveryRunTests(unittest.TestCase):
    """The whole recovery on a synthetic league of five: ten pairings, four of them lost by default by one athlete."""
    DAY='2022-05-21'
    PEOPLE={901:'ALPHA',902:'BETA',903:'GAMMA',904:'DELTA',25306:'OMEGA'}  # the script names who withdrew by registration number
    PLAYED={'1':(901,902),'2':(901,903),'3':(901,904),'4':(902,903),'5':(904,902),'6':(903,904)}
    DEFAULTS={'7':(901,25306),'8':(25306,902),'9':(903,25306),'10':(25306,904)}

    def prepare(self,edit=None,base=None,spec=None):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        archive=Archive(tmp.name)
        part={'roster':[dict(person(number,last),ID=number+5000,EventID=510,CategoryID=291,Team=0,clubname='Club A') for number,last in self.PEOPLE.items()],
              'day':[],'games':[],'table':[]}
        people=dict(zip(self.PEOPLE,part['roster']))
        wins,losses,defaults=[dict.fromkeys(self.PEOPLE,0) for _ in range(3)]
        for n,(game,(home,away)) in enumerate({**self.PLAYED,**self.DEFAULTS}.items()):
            part['day'].append({'games':{'ID':game,'Date':self.DAY,'Time':f'1{n}:00','Table':'2','AA':n},'homep':dict(people[home]),'awayp':dict(people[away])})
            out=game in self.DEFAULTS
            part['games'].append([game,str(n),f'22-05-21 / 1{n}:00','2',f'{self.PEOPLE[home]} A. - {self.PEOPLE[away]} A.',
                                  'W.O' if out else '11-1 11-2 11-3','0 - 3' if home==25306 else '3 - 0'])
            if out:
                defaults[25306]+=1
            else:
                wins[home]+=1
                losses[away]+=1
        part['table']=[[str(n),f'{last} A. - Club A',wins[i],losses[i],defaults[i],2*wins[i]+losses[i]] for n,(i,last) in enumerate(self.PEOPLE.items(),1)]
        if edit:
            edit(part)
        archive.event('510',groups_visited=7,phases=['groups'],categories_discovered=1,categories_selected=1)
        for n in range(11):
            archive.single('510',f'ttscore-game-9{n}',person(905,'SIGMA'),person(906,'TAU'),'2022-05-20')
        for number,last in self.PEOPLE.items():
            archive.player(person(number,last))
        archive.coverage['reviewed_individual_leagues']={}
        rows=''.join('<tr>'+''.join(f'<td>{c}</td>' for c in line)+'</tr>' for line in part['table'])
        keys={'nav':archive.page('/customer/24/event/510','tournament_groups_league.php?event=510&customer=24'),
              'selector':archive.page('/tournament_groups_league.php?event=510&customer=24',
                                      '<select name="agecategoryid_league"><option value="291">ΕΦΗΒΩΝ</option></select>',cited=False),
              'standings':archive.page('/tournament_groups_league.php',f'<div data-id="138690"><table><tr><th>1</th></tr>{rows}</table></div>',{'event':'510'},cited=False),
              'schedule':archive.page('/tournament_groups_league.php?group=138690&customer=24',schedule(0,*part['games']),cited=False),
              'roster':archive.page('/tournament_players.php',part['roster'],{'event':'510'},cited=False),
              'day':archive.page('/event_schedule.php?event=510&date=2022-05-21',{'data':part['day']},cited=False)}
        archive.spec={'date':self.DAY,'event':'510','group':'138690','category':'291','identity':'federation_registration',**keys,
                      'matches':sorted(self.PLAYED),'excluded_walkovers':sorted(self.DEFAULTS),'players':[f'httf-{n}' for n in (901,902,903,904)],
                      'evidence':{key:archive.sha(key) for key in keys.values()}}
        if spec:
            spec(archive.spec)
        if base:
            base(archive)
        archive.export()
        return archive

    def recover(self,archive):
        with archive.pin(league,archive.spec,'SCOPE','PIN'):
            archive.recover(league)

    def test_the_round_robin_joins_the_archive_and_the_defaults_stay_out(self):
        archive=self.prepare()
        self.recover(archive)
        added=archive.rows('matches')
        before=archive.rows('matches',archive.base)
        self.assertEqual({i:added[i] for i in before},before,'nothing published before is changed')
        self.assertEqual(set(added)-set(before),{'ttscore-game-'+game for game in self.PLAYED})
        row=added['ttscore-game-5']
        self.assertEqual([row[k] for k in ('player1_id','player2_id','winner_id','games','date','category','phase','round','event_id')],
                         ['httf-904','httf-902','httf-904','11:1|11:2|11:3',self.DAY,'ΕΦΗΒΩΝ','groups','4','ttscore-510'])
        event=archive.after()['events']['510']
        self.assertEqual((event['singles'],event['groups_visited'],event['phases'],event['categories_selected']),(17,8,['league','groups'],2))
        self.assertEqual(archive.after()['reviewed_individual_leagues']['510'],archive.spec)
        self.assertEqual(archive.rows('players'),archive.rows('players',archive.base),'every athlete was known already')
        archive.base,archive.out=archive.out,archive.root/'again'
        with self.assertRaisesRegex(league.DataError,'Changed baseline'):
            self.recover(archive)

    def test_a_page_that_says_something_else_stops_the_recovery_with_nothing_written(self):
        def game(n,position,value):
            return lambda part:part['games'][n].__setitem__(position,value)
        def turned(part):
            part['games'][0][4]='BETA A. - ALPHA A.'
        for name,edit,said in (
                ('one athlete less',lambda p:p['roster'].pop(),'Roster changed'),
                ('another event',lambda p:p['roster'][0].update(EventID=511),'Wrong roster'),
                ('another category',lambda p:p['roster'][0].update(CategoryID=1),'Wrong roster'),('a team',lambda p:p['roster'][0].update(Team=1),'Wrong roster'),
                ('no registration',lambda p:p['roster'][0].update(AM='0'),'Wrong roster'),
                ('another name',lambda p:p['roster'][0].update(LastName='SIGMA'),'Unconfirmed name'),
                ('another day',lambda p:p['day'][0]['games'].update(Date='2022-05-22'),'Daily schedule differs'),
                ('another time',lambda p:p['day'][0]['games'].update(Time='19:00'),'Daily schedule differs'),
                ('another number that day',lambda p:p['day'][0]['games'].update(AA=9),'Daily schedule differs'),
                ('another name that day',lambda p:p['day'][0]['homep'].update(LastName='SIGMA'),'Identity mismatch'),
                ('against oneself',lambda p:(p['games'][0].__setitem__(4,'ALPHA A. - ALPHA A.'),p['day'][0].update(awayp=p['day'][0]['homep'])),'Duplicate pairing'),
                ('a match over seven games',lambda p:p['games'][0].__setitem__(slice(5,7),['11-1 11-1 11-1 11-1','4 - 0']),'Incomplete singles'),
                ('a line twice in the table',lambda p:p['table'].append(p['table'][0]),'League totals disagree'),
                ('an unknown club',lambda p:p['roster'][0].update(clubname='Club Z'),'Unknown club'),
                ('a game less',lambda p:p['games'].pop(),'Unexpected league schedule'),
                ('a game more that day',lambda p:p['day'].append({'games':{'ID':'77'}}),'Unexpected calendar difference'),
                ('a game twice that day',lambda p:p['day'].append(p['day'][0]),'absent or ambiguous'),
                ('another table',game(0,3,'9'),'Daily schedule differs'),
                ('one side',game(0,4,'ALPHA A.'),'Expected two sides'),
                ('names the other way round',turned,'Identity mismatch'),
                ('the same pair twice',lambda p:(p['games'][1].__setitem__(4,'ALPHA A. - BETA A.'),p['day'][1].update(awayp=p['day'][0]['awayp'])),'Duplicate pairing'),
                ('a default that was played',game(6,5,'11-1 11-1 11-1'),'Walkover changed'),
                ('a default without a full score',game(6,6,'2 - 0'),'Unexpected default score'),
                ('a default given to the other side',game(6,6,'0 - 3'),'Incomplete round robin'),
                ('no score yet',game(0,6,''),'Incomplete singles'),
                ('a table that adds up otherwise',lambda p:p['table'][0].__setitem__(2,9),'League totals disagree'),
                ('a line less in the table',lambda p:p['table'].pop(),'Missing league participant')):
            with self.subTest(name),self.assertRaisesRegex(league.DataError,said):
                archive=self.prepare(edit)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_an_archive_or_evidence_other_than_the_reviewed_one_is_refused(self):
        def other(kind,path,body,form=None):
            def change(archive):
                key=archive.page(path,body,form,cited=kind=='nav')
                archive.spec['evidence'][key]=archive.sha(key)
            return change
        def cited(archive):
            archive.requests[archive.spec['day']]=archive.meta(archive.spec['day'])
        def nav_changed(archive):
            archive.requests[archive.spec['nav']]['sha256']='0'*64
        def played(archive):
            archive.single('510','ttscore-game-88',person(901,'ALPHA'),person(902,'BETA'),self.DAY)
            archive.coverage['events']['510']['singles']=11
        def event(**values):
            return lambda a:a.coverage['events']['510'].update(values)
        def doubles(archive):
            key=archive.page('/tournament_groups_league.php?group=138690&customer=24',schedule(1),cited=False)
            archive.spec['evidence'][key]=archive.sha(key)
        for name,base,said in (
                ('other athletes in the review',lambda a:a.spec['players'].pop(),'Incomplete round robin'),('a doubles page',doubles,'Wrong group or discipline'),
                ('another count of groups',event(groups_visited=8),'Changed baseline'),('read up to a date',event(snapshot_date='2022-05-01'),'Changed baseline'),
                ('a league already read',lambda a:a.coverage['leagues'].update({'510':{}}),'Changed baseline'),
                ('a league already recovered',lambda a:a.coverage['reviewed_individual_leagues'].update({'510':{}}),'Changed baseline'),
                ('a changed page',lambda a:a.spec['evidence'].update({a.spec['day']:'0'*64}),'Wrong evidence for day'),
                ('a page already cited',cited,'Already known source'),('another event page cited',nav_changed,'Changed navigation'),
                ('no league link',other('nav','/customer/24/event/510','nothing'),'League link missing'),
                ('another category',other('selector','/tournament_groups_league.php?event=510&customer=24',
                                          '<select name="agecategoryid_league"><option value="1">x</option></select>'),'Category changed'),
                ('another group',other('standings','/tournament_groups_league.php','<div data-id="1"></div>',{'event':'510'}),'Wrong group'),
                ('a result already held',lambda a:(a.single('510','ttscore-game-1',person(905,'SIGMA'),person(906,'TAU'),'2022-05-20'),
                                                   a.coverage['events']['510'].update(singles=11)),'calendar difference'),
                ('the pair met that day already',played,'Duplicate pairing'),
                ('another count',lambda a:a.coverage['events']['510'].update(singles=12),'Changed baseline')):
            with self.subTest(name),self.assertRaisesRegex(league.DataError,said):
                archive=self.prepare(base=base)
                self.recover(archive)
            self.assertFalse(archive.out.exists())
        archive=self.prepare()
        with archive.pin(league,archive.spec,'SCOPE','PIN'):
            archive.root.joinpath('review.json').write_text('{}')
            with self.assertRaisesRegex(league.DataError,'Changed scope'):
                archive.recover(league)
