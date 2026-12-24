import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))  # the shared fixtures
import recover_draw_playoff_gaps as imp  # noqa: E402
from import_csv import DataError  # noqa: E402
from offline_recovery import Archive, person, rubber, unused  # noqa: E402
from ttscore import BASE, digest  # noqa: E402


class DrawPlayoffTests(unittest.TestCase):
    def test_exact_scope(self):
        blob = imp.REVIEW.read_bytes()
        self.assertEqual(imp.digest(blob), imp.SHA)
        spec = json.loads(blob)
        entries = spec['entries']
        self.assertEqual(len(entries), 17)
        self.assertEqual(len({r['event'] for r in entries.values()}), 16)
        self.assertEqual(sum(r['kind']=='doubles' for r in entries.values()), 2)
        self.assertEqual([k for k,r in entries.items() if r['basis']=='team'], ['ttscore-team-game-109150'])
        for key, entry in entries.items():
            row = entry['row']
            self.assertEqual(key, row['id'])
            self.assertIn(row['source_id'],spec['evidence'])
            games = imp.omit_gap(entry['raw'], (int(row['score1']),int(row['score2'])))
            self.assertEqual('|'.join(f'{a}:{b}' for a,b in games), row['games'])
            if entry['kind']=='doubles':
                self.assertEqual(row['identity_status'],'source_pair_labels_only')
                self.assertNotIn('player1_id',row)
        self.assertEqual(entries['ttscore-game-229182']['row']['games'], '8:11|7:11|0:11')

    def test_unreviewed_data_fails_closed(self):
        with patch.object(imp, 'SHA', 'changed'), self.assertRaisesRegex(DataError,'Review changed'):
            imp.recover(Path('unused'),Path('unused2'),Path('unused3'))

    def test_no_invented_scores(self):
        for raw in ('11:1|11:3|11:9','11:1|11:3|11:9|0:0','0:0|11:1|11:3|11:9',
                    '11:1|0:0|0:0|11:3|11:9','11:0|0:0|11:0|11:0','11:1|0:0|11:3|11:9|11:2'):
            with self.assertRaises(DataError):
                imp.omit_gap(raw,(3,0))


PEOPLE={901:'ALPHA',902:'BETA',903:'GAMMA',904:'DELTA'}
CLUBS=['club-name-'+digest(name.encode())[:16] for name in ('Club A','Club B')]
HOME={i:(i,person(910+n,'HOME'+str(n))) for n,i in enumerate(('14626','14627','14628'),1)}
AWAY={i:(i,person(920+n,'AWAY'+str(n))) for n,i in enumerate(('14623','14624','14625'),1)}
ROTATION=(('14626','14623'),('14627','14624'),('14628','14625'),('14627','14623'),('14626','14625'),('14628','14624'))  # pinned in the script


class DrawPlayoffRunTests(unittest.TestCase):
    """The whole recovery on a synthetic archive: fourteen singles and two doubles from the draws of one
    competition, and the playoff single. In the draw the empty game shows as -0."""

    def draw_entry(self,archive,n,kind='singles',edit=None):
        game='70957' if n==14 else str(1000+n)
        group,day=str(3000+n),f'2020-04-{n:02}'
        double=kind=='doubles'
        labels=('ALPHA. / BETA','GAMMA. / DELTA') if double else ('ALPHA A.','BETA A.')
        part={'cells':['0',f'{day[2:]} / 10:00','' if n==14 else '2',' - '.join(labels),'5-11 0-0 9-11 10-12','0 - 3'],
              'tokens':'5,-0,9','winner':1,'day':f'{day[2:]} / 10:00 / Table:2','roster':[
                  dict(person(number,PEOPLE[number]),ID=ident,Team='0',EventID='9',CategoryID='5',clubname=club)
                  for number,ident,club in ((901,21,'Club A'),(902,22,'Club B'))],'group':group,'ids':(21,22),'bye':''}
        sides=[{'LastName':label} for label in labels] if double else [person(901,'ALPHA'),person(902,'BETA')]
        part['calendar']=[] if n==14 else [{'games':{'ID':game,'Date':day,'Table':'2','AA':0,'Time':'10:00'},'homep':sides[0],'awayp':sides[1]}]
        if edit:
            edit(part)
        source=archive.results('9',group,[game,*part['cells']],discipline=int(double))
        def side(j,score=''):
            link=f'<a data-original-title="{labels[j]}">P{score}</a>' if double else f'<a onclick="loadPlayer(24,1,{part["ids"][j]})">P</a>{part["bye"] if j==0 else ""}{score}'
            won=j==part['winner']
            return link,won
        items=''.join(f'<li class="game {"winner" if won else ""}">{link}</li>'+(f'<li data-gameid="{game}" data-groupid="{part["group"]}">'
                      f'<div class="game-info">{part["day"]}</div></li>' if j==0 else '') for j,(link,won) in enumerate(map(side,(0,1))))
        score=f'<span class="score">{part["tokens"]}</span>'
        summary=archive.page('/tournament_ko_games.php',f'<ul class="koround">{items}</ul><ul class="koround"><div class="winner ko-position">'
                             f'{side(part["winner"],score)[0]}</div></ul>',{'event':'9','n':str(n)})
        roster=archive.page('/tournament_players.php',part['roster'],{'event':'9','n':str(n)})
        day_key=archive.page(f'/event_schedule.php?event=9&date={day}',{'data':part['calendar']},cited=False)
        ident='ttscore-game-'+game
        who=({'side1_name':labels[0],'side2_name':labels[1],'winner_side':'2','identity_status':'source_pair_labels_only'} if double else
             {'player1_id':'httf-901','player2_id':'httf-902','winner_id':'httf-902','club1_id':CLUBS[0],'club2_id':CLUBS[1]})
        return ident,{'event':'9','kind':kind,'basis':'draw','fixture':'','raw':'5:11|0:0|9:11|10:12','source_key':source,'summary':summary,'roster':roster,
                      'day_key':day_key,'category_id':'5','group':group,'pair':['',''] if double else ['21','22'],
                      'row':{'id':ident,'event_id':'ttscore-9','category':'Men','phase':'knockout','round':'0','date':day,'score1':'0','score2':'3',
                             'games':'5:11|9:11|10:12','best_of':'5','status':'completed','source_id':source,
                             'source_url':f'{BASE}/rounds_schedule2.php?group={group}&customer=24',**who}}

    def playoff_entry(self,archive,edit=None):
        lines=[rubber(str(109147+j),HOME[h],AWAY[a],'11:5|11:5|11:5' if j%2==0 or j==3 else '5:11|5:11|5:11','3-0' if j%2==0 or j==3 else '0-3')
               for j,(h,a) in enumerate(ROTATION)]
        lines[3]=rubber('109150',HOME['14627'],AWAY['14623'],'11:6|11:6|8:11|0:0|12:10','3-1')
        lines.append(rubber('109153',HOME['14626'],AWAY['14623'],'5:11|5:11|5:11','0-3',partners=(HOME['14627'],AWAY['14624'])))
        part={'lines':lines}
        if edit:
            edit(part)
        archive.event('754')
        source,sheet=archive.fixture('754','238569','2020-05-01',part['lines'],round_='2',shown=part.get('shown'))
        ident='ttscore-team-game-109150'
        return ident,{'event':'754','kind':'singles','basis':'team','fixture':'238569','raw':'11:6|11:6|8:11|0:0|12:10','source_key':sheet,'summary':source,
                      'roster':'','day_key':'','row':{'id':ident,'event_id':'ttscore-754','date':'2020-05-01','player1_id':'httf-912','player2_id':'httf-921',
                      'winner_id':'httf-912','status':'completed','score1':'3','score2':'1','games':'11:6|11:6|8:11|12:10','best_of':'5','round':'2','category':'Men',
                      'phase':'groups','fixture_id':'ttscore-game-238569','club1_id':CLUBS[0],'club2_id':CLUBS[1],'source_id':sheet,
                      'source_url':f'{BASE}/game-team.php?game=238569&customer=24'}}

    def prepare(self,singles=None,doubles=None,playoff=None,base=None,short=False,untabled=None):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        archive=Archive(tmp.name)
        archive.event('9')
        for number,last in PEOPLE.items():
            archive.player(person(number,last))
        entries=[self.draw_entry(archive,n,edit={1:singles,14:untabled}.get(n)) for n in ((1,14) if short else range(1,15))]
        entries+=[self.draw_entry(archive,n,'doubles',doubles if n==20 else None) for n in (20,21)]
        entries.append(self.playoff_entry(archive,playoff))
        archive.review={'reviewed':'2026-12-15','entries':dict(entries)}
        archive.review['evidence']={key:archive.sha(key) for key in sorted({e[k] for _,e in entries for k in ('source_key','summary','roster','day_key') if e[k]})}
        if base:
            base(archive)
        archive.export()
        return archive

    def recover(self,archive):
        with archive.pin(imp,archive.review):
            archive.recover(imp)

    def test_the_reviewed_results_join_the_archive_without_the_empty_game(self):
        archive=self.prepare()
        self.recover(archive)
        for kind,size in (('matches',15),('doubles',2)):
            before,after=archive.rows(kind,archive.base),archive.rows(kind)
            self.assertEqual({ident:after[ident] for ident in before},before,'nothing published before is changed')
            added={ident:row for ident,row in after.items() if ident not in before}
            self.assertEqual(len(added),size)
            self.assertEqual(added,{ident:archive.review['entries'][ident]['row'] for ident in added})
        coverage=archive.after()
        self.assertEqual((coverage['events']['9']['singles'],coverage['events']['9']['doubles'],coverage['events']['754']['singles']),(14,2,6))
        self.assertEqual(coverage['team_tournaments']['754'],{'singles_imported':6,'doubles_imported':1,'excluded_rows':0,'review_rows':0})
        self.assertEqual(coverage['reviewed_draw_playoff_gaps'],archive.review)
        archive.base,archive.out=archive.out,archive.root/'again'
        with self.assertRaisesRegex(DataError,'Already staged'):
            self.recover(archive)

    def refused(self,side,*cases):
        for name,edit,said in cases:
            with self.subTest(name),self.assertRaisesRegex(DataError,said):
                archive=self.prepare(**{side:edit},short=True)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_a_draw_result_is_taken_only_as_the_draw_the_roster_and_the_day_confirm_it(self):
        def cell(n,value):
            return lambda p:p['cells'].__setitem__(n,value)
        self.refused('singles',
            ('another score',cell(4,'5-11 0-0 9-11 9-11'),'Changed raw score'),
            ('other points in the draw',lambda p:p.update(tokens='5,-0,8'),'Draw points disagree'),
            ('another winner in the draw',lambda p:p.update(winner=0),'Draw disagreement'),
            ('another day in the draw',lambda p:p.update(day='20-04-09 / 10:00'),'Draw disagreement'),
            ('a bye',lambda p:p.update(bye='<i class="ko-bye"></i>'),'Draw disagreement'),('another group in the draw',lambda p:p.update(group='1'),'Draw disagreement'),
            ('another athlete in the draw',lambda p:p.update(ids=(23,22)),'Draw disagreement'),
            ('another competition',lambda p:p['roster'][0].update(EventID='8'),'Wrong event registration'),('a team',lambda p:p['roster'][0].update(Team='1'),'Wrong event registration'),
            ('another time',lambda p:p['calendar'][0]['games'].update(Time='11:00'),'Calendar mismatch'),
            ('not on that day',lambda p:p['calendar'].clear(),'Expected one day listing'),
            ('another athlete that day',lambda p:p['calendar'][0]['homep'].update(AM='999'),'Daily registration mismatch'),
            ('another category',lambda p:p['roster'][0].update(CategoryID='6'),'Wrong event registration'),
            ('no registration',lambda p:p['roster'][0].update(AM='0'),'Wrong event registration'),
            ('nobody of that number',lambda p:p['roster'].pop(),'Expected one registration'),
            ('another club',lambda p:p['roster'][0].update(clubname='Club Z'),'Unreviewed result'))
        self.refused('untabled',('a day listing where the review saw none',lambda p:p['calendar'].append({'games':{'ID':'70957'}}),'Unexpected table assignment'),
                     ('a table where the review saw none',cell(2,'4'),'Unexpected table assignment'))
        self.refused('doubles',('other names that day',lambda p:p['calendar'][0]['homep'].update(LastName='SIGMA. / TAU'),'Pair schedule mismatch'),
                     ('other points in the draw',lambda p:p.update(tokens='5,-0,8'),'Draw points disagree'))

    def test_a_drawn_pair_is_read_only_beside_its_own_game(self):
        def body(first='ALPHA. / BETA',score_of='GAMMA. / DELTA',scores=1):
            span=f'<a data-original-title="{score_of}">P<span class="score">5,6,7</span></a>'
            return (f'<ul class="koround"><a data-original-title="{first}">P</a><li data-gameid="7"></li><a data-original-title="GAMMA. / DELTA">P</a></ul>'
                    f'<ul class="koround">{span*scores}</ul>')
        labels=['ALPHA. / BETA','GAMMA. / DELTA']
        self.assertEqual(imp.pair_tokens(body(),'7',labels,1),'5,6,7')
        for page,said in ((body(first='SIGMA / TAU'),'Wrong pair labels'),(body(score_of='ALPHA. / BETA'),'advancing pair'),(body(scores=2),'advancing pair'),
                          (body(scores=0),'advancing pair'),(body().replace('"7"','"8"'),'Expected one round')):
            with self.assertRaisesRegex(DataError,said):
                imp.pair_tokens(page,'7',labels,1)

    def test_the_playoff_single_is_taken_only_when_the_whole_sheet_reconciles(self):
        def line(n,**values):
            return lambda p:p['lines'][n]['team_games'].update(values)
        self.refused('playoff',
            ('another score',line(3,**{'5H':'13','5A':'11'}),'Changed raw playoff score'),
            ('a sixth game',line(3,**{'6H':'11','6A':'1'}),'Changed raw playoff score'),
            ('an eighth line',lambda p:p['lines'].append(unused('109154')),'Wrong team score'),('a walkover',lambda p:p.update(shown={4:'W.O'}),'Wrong team score'),
            ('another round shown',lambda p:p.update(shown={0:'9'}),'Wrong team score'),
            ('a single to end with',line(6,Home_2='-1',Away_2='-1'),'Fixture detail mismatch'),
            ('another rotation',lambda p:p['lines'][0].update(rubber('109147',HOME['14627'],AWAY['14623'],'11:5|11:5|11:5','3-0')),'Unreviewed rotation'),
            ('a line less',lambda p:p['lines'].pop(1),'Wrong team score'),
            ('another athlete',lambda p:p['lines'][3].update(homep_1=person(913,'HOME3')),'Unreviewed result'))

    def test_an_athlete_known_here_by_no_federation_number_is_refused(self):
        local='ttscore-local-754-14627'
        def reviewed(archive):
            archive.importer.player('','NOBODY A','754-14627',archive.listing)
            archive.review['entries']['ttscore-team-game-109150']['row'].update(player1_id=local,winner_id=local)
        with self.assertRaisesRegex(DataError,'Registration missing'):
            self.recover(self.prepare(playoff=lambda p:p['lines'][3].update(homep_1=person('','NOBODY')),base=reviewed,short=True))

    def test_an_archive_evidence_or_review_other_than_the_reviewed_one_is_refused(self):
        def event(**values):
            return lambda a:a.coverage['events']['9'].update(values)
        def fixture(**values):
            return lambda a:a.data['fixtures']['ttscore-game-238569'].update(values)
        def beside(**values):
            return lambda a:a.data['matches']['ttscore-team-game-109147'].update(values)
        def extra(archive):
            archive.single('754','ttscore-team-game-777',person(901,'ALPHA'),person(902,'BETA'),'2020-05-01')
            archive.data['matches']['ttscore-team-game-777']['fixture_id']='ttscore-game-238569'
        def unregistered(archive):
            del archive.data['players']['httf-901']
        for name,base,said in (
                ('part of the review',None,'Wrong scope'),
                ('a changed page',lambda a:a.review['evidence'].update({next(iter(a.review['evidence'])):'0'*64}),'Changed live evidence'),
                ('an open competition',event(scope='available_results'),'open event'),('one read up to a date',event(snapshot_date='2020-04-02'),'open event'),
                ('no issue on record',lambda a:a.coverage['issues'].clear(),'Expected one prior issue'),
                ('another issue',lambda a:a.coverage['issues'][0].update(reason='walkover'),'Different issue'),
                ('another count',event(singles=9),'Stale coverage'),
                ('an athlete the archive has never seen',unregistered,'Registration missing'),
                ('the pair met that day already',lambda a:a.single('754','ttscore-game-5',person(902,'BETA'),person(901,'ALPHA'),'2020-04-01'),'Duplicate'),
                ('another team match in the review',lambda a:a.review['entries']['ttscore-team-game-109150'].update(fixture='1'),'Unexpected fixture'),
                ('a team match not finished',fixture(status='scheduled'),'Unexpected fixture'),
                ('a result already held',lambda a:a.single('9','ttscore-game-1001',person(903,'GAMMA'),person(904,'DELTA'),'2020-06-01'),'Existing row'),
                ('a result under another name',lambda a:a.rename('ttscore-game-1001'),'Unreviewed result'),
                ('no row excluded',lambda a:a.coverage['team_tournaments']['754'].update(excluded_rows=0),'Unexpected playoff scope'),
                ('another athlete beside it',beside(player2_id='httf-902'),'Fixture detail mismatch'),('another round beside it',beside(round='9'),'Fixture detail mismatch'),
                ('another fixture',fixture(source_id=None),'Unexpected fixture'),('another fixture score',fixture(home_score='5'),'Wrong team score'),
                ('another score beside it',beside(games='11:5|11:5|11:6'),'Fixture detail mismatch'),
                ('a result the sheet does not have',extra,'Incomplete fixture'),
                ('two rows under review',lambda a:a.coverage['team_tournaments']['754'].update(review_rows=2),'Unexpected playoff scope')):
            with self.subTest(name),self.assertRaisesRegex(DataError,said):
                archive=self.prepare(base=base,short=True)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_it_writes_only_to_a_new_folder_outside_the_archive_and_its_evidence(self):
        archive=self.prepare(playoff=lambda p:p['lines'][3]['team_games'].update(ID='109155'),
                             base=lambda a:[i.update(row='109150') for i in a.coverage['issues'] if i.get('row')],short=True)
        with self.assertRaisesRegex(DataError,'Wrong single'):  # the sheet has another row in its place
            self.recover(archive)
        self.assertFalse(archive.out.exists())
        archive=self.prepare(short=True)
        (archive.root/'there').mkdir()
        for out in (archive.root/'there',archive.base,archive.base/'sub',archive.capture/'sub',imp.ROOT/'imports'/'sub'):
            archive.out=out
            with self.subTest(out.name),self.assertRaisesRegex(DataError,'fresh staging'):
                self.recover(archive)
