"""Batch safety and source-routing regressions (synthetic competition data)."""
import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import traceback
import types
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))  # the shared fixtures, also when run as tests.test_batch_import
import batch_import
from batch_import import make_plan, merge_event, batch_coverage, catalog_fingerprint, resume_archive, prioritized_queue
from historical import History
from ttscore import Client, DataError, Importer
import test_ttscore
from test_historical import Source, forget, no_network, rows


class PlanTests(unittest.TestCase):
    def test_available_scope_includes_active_and_undated_but_not_future_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'events.csv').write_text('id,season,start_date,end_date\n'
                'ttscore-1,2026-27,2026-09-01,2027-03-01\n'
                'ttscore-2,2020-21,,\n'
                'ttscore-3,2026-27,2026-12-01,2026-12-02\n')
            (root/'provenance.json').write_text(json.dumps({'coverage':{'events':{},'leagues':{}}}))
            plan=make_plan(root,'2026-11-20',include_available=True)
            self.assertEqual({r['event']:r['date_status'] for r in plan['queue']},{'1':'ongoing','2':'undated'})
            self.assertTrue(all(r['scope']=='available_results' for r in plan['queue']))
            self.assertEqual(plan['deferred'][0]['event'],'3')
            self.assertEqual(plan['deferred'][0]['reason'],'not_started_by_cutoff')
            self.assertFalse(make_plan(root,'2026-11-20')['queue'])
    def test_priority_preserves_scope_and_records_actual_merge_order(self):
        plan={'as_of':'2023-01-01','queue':[{'event':'1'},{'event':'2'},{'event':'3'}],'deferred':[]}
        self.assertEqual([r['event'] for r in prioritized_queue(plan,['3','3'])],['3','1','2'])
        self.assertEqual([r['event'] for r in plan['queue']],['1','2','3'])
        with self.assertRaisesRegex(DataError,'frozen eligible'):prioritized_queue(plan,['4'])
        class Client:
            def __init__(self):self.records={}
        imp=History(Client())
        for ident in ('3','1','3'):
            batch_coverage(imp,plan)
            merge_event(imp,{'data':{},'requests':{},'coverage':{'events':{ident:{}},'issues':[{'event':ident,'reason':'explicit source gap'}]},'adapter_sha256':'v1'},ident)
        self.assertEqual(batch_coverage(imp,plan)['processed_order'],['3','1'])
        self.assertEqual(batch_coverage(imp,plan)['pending_events'],['2'])
        self.assertEqual([issue['event'] for issue in imp.coverage['issues']],['3','1'])
    def test_interrupted_managed_export_recovers_without_overwriting_unmanaged_data(self):
        import contextlib
        import io
        class Client:
            def __init__(self):self.records={}
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()):
            root=Path(tmp);baseline=root/'baseline';stage=root/'stage'
            imp=History(Client());imp.export(baseline)
            for managed in (True,False):
                imp.coverage['batch']={'runner':'ttscore-batch-v1'} if managed else {}
                imp.export(stage)
                (stage/'matches.csv').write_text('broken\n')
                if managed:
                    restored=resume_archive(Client(),stage,baseline)
                    self.assertEqual(restored.data['matches'],{})
                else:
                    with self.assertRaises(DataError):resume_archive(Client(),stage,baseline)
                self.assertEqual((stage/'matches.csv').read_text(),'broken\n')
    def test_derived_type_does_not_invalidate_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'events.csv'
            path.write_text('id,name,season,end_date\nttscore-1,Event,2020-21,2021-01-01\n')
            before=catalog_fingerprint(path)
            path.write_text('id,name,season,end_date,type\nttscore-1,Event,2020-21,2021-01-01,league\n')
            self.assertEqual(catalog_fingerprint(path),before)
            path.write_text('id,name,season,end_date,type\nttscore-1,Event,2020-21,2021-02-01,league\n')
            self.assertNotEqual(catalog_fingerprint(path),before)
    def test_round_robin_cutoff_and_existing_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            rows=[('1','2020-21','2021-01-01'),('2','2020-21','2021-02-01'),
                  ('3','2021-22','2022-01-01'),('4','2021-22','2022-02-01'),
                  ('5','2022-23',''),('6','2022-23','2023-01-01'),('7','2022-23','2023-01-02')]
            with (root/'events.csv').open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['id','season','end_date']);w.writerows(('ttscore-'+i,s,d) for i,s,d in rows)
            (root/'provenance.json').write_text(json.dumps({'coverage':{'events':{'1':{}},'leagues':{}}}))
            plan=make_plan(root,'2023-01-01')
            self.assertEqual([x['event'] for x in plan['queue']],['2','3','4'])
            self.assertEqual({x['event'] for x in plan['deferred']},{'5','6','7'})
            self.assertEqual(plan['previously_processed'],['1'])
            self.assertEqual(plan,make_plan(root,'2023-01-01'))
    def test_pending_is_not_complete(self):
        imp=History(None);imp.coverage['events']={'1':{'status':'partial'}}
        plan={'as_of':'2023-01-01','queue':[{'event':'1'},{'event':'2'}],'deferred':[{'event':'3','reason':'undated'}]}
        result=batch_coverage(imp,plan)
        self.assertEqual(result['attempted'],1);self.assertEqual(result['pending_events'],['2'])
        self.assertFalse(result['historical_complete'])
    def test_merge_does_not_overwrite_athlete_identity(self):
        class Client:records={}
        imp=History(Client());imp.player('1','Current Name','x','source')
        saved={'data':{'players':{'httf-1':{'id':'httf-1','name':'Historical Name','aliases':''}}},
               'requests':{},'coverage':{'events':{'8':{}},'issues':[]},'adapter_sha256':'v1'}
        merge_event(imp,saved,'8')
        self.assertEqual(imp.data['players']['httf-1']['name'],'Current Name')
        self.assertIn('Historical Name',imp.data['players']['httf-1']['aliases'])
    def test_changed_doubles_members_are_a_conflict(self):
        imp=History(None);row={'id':'d1','event_id':'e','partner1_id':'p1','partner2_id':'p2'}
        imp.put('doubles',row)
        with self.assertRaisesRegex(DataError,'conflicting'):imp.put('doubles',{**row,'partner1_id':'p3'})


class RoutingTests(unittest.TestCase):
    def test_available_results_have_explicit_partial_scope_and_cutoff(self):
        class Client:
            def get(self,*args):return "loadQueryResults('https://app.ttscore.io/tournament_groups_league.php?event=8&customer=24')",'source'
        imp=History(Client());imp.data['events']['ttscore-8']={'start_date':'2026-09-01','end_date':'2027-03-01'}
        imp.league=lambda event:None
        with self.assertRaises(DataError):imp.event('8',as_of='2026-11-20')
        record=imp.event('8',as_of='2026-11-20',available_results=True)
        self.assertEqual(imp.result_cutoff,'2026-11-20')
        self.assertEqual(record['status'],'partial')
        self.assertEqual(record['date_status'],'ongoing')
        self.assertEqual(record['snapshot_date'],'2026-11-20')
        imp.data['events']['ttscore-8']={'start_date':'2026-12-01','end_date':'2026-12-02'}
        with self.assertRaises(DataError):imp.event('8',as_of='2026-11-20',available_results=True)
        imp.data['events']['ttscore-8']={}
        self.assertEqual(imp.event('8',as_of='2026-11-20',available_results=True)['date_status'],'undated')
    def test_broken_category_does_not_hide_later_category(self):
        class Client:
            def get(self,*args):return '<select name="agecategoryid_groups"><option value="1">Broken</option><option value="2">Valid</option></select>','selector'
        imp=History(Client());imp.counts={'categories_discovered':0,'categories_selected':0}
        visited=[]
        def category(event,phase,path,field,series,cat,label):
            visited.append(cat)
            if cat=='1':raise DataError('source layout changed')
        imp.category=category
        imp.phase('8','groups','/rounds_schedule2.php?event=8&customer=24','agecategoryid_groups')
        self.assertEqual(visited,['1','2'])
        self.assertEqual(imp.counts['categories_visited'],1)
        self.assertEqual(imp.coverage['issues'][0]['category'],'Broken')
    def test_public_league_navigation_routes_to_league(self):
        class Client:
            def get(self,*args):return "loadQueryResults('https://app.ttscore.io/tournament_groups_league.php?event=8&customer=24')",'source'
        imp=History(Client());imp.data['events']['ttscore-8']={'end_date':'2020-01-01'}
        visited=[];imp.league=lambda event:visited.append(event)
        result=imp.event('8',as_of='2021-01-01')
        self.assertEqual(visited,['8']);self.assertEqual(result['phases'],['league'])
    def test_team_tournament_imports_fixture_and_rubbers(self):
        entry,_=test_ttscore.SourceTests().sample()
        class Client:
            def get(self,path,form=None):
                if path.startswith('/rounds_schedule2'):
                    return ('<script>refreshScheduleTable(2)</script><table id="scheduleTable"><tr id="game-2">'
                            '<td>1</td><td>20-01-01 / 10:00</td><td>1</td><td>Club A - Club B</td>'
                            '<td></td><td>1-0</td></tr></table>'),'schedule'
                if path.startswith('/game-team'):return '/admin/ajax/team_games.php?game=2','sheet'
                return json.dumps({'data':[entry]}),'results'
        imp=History(Client());imp.import_schedule('8','groups','Team','7',{}, {})
        self.assertEqual(len(imp.data['fixtures']),1)
        self.assertEqual(imp.data['matches']['ttscore-team-game-1']['phase'],'groups')
        self.assertEqual(imp.coverage['team_tournaments']['8']['singles_imported'],1)


class BatchRunTests(unittest.TestCase):
    """main() and its workers in this process: an offline cache, and every path inside one temporary folder."""
    AS_OF='2026-11-20'
    def setUp(self):
        no_network(self)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        folder=Path(tmp.name)
        self.cache,self.base,self.out=folder/'cache',folder/'base',folder/'staged'
        self.plan,self.state,self.pause,self.checkpoints=folder/'plan.json',folder/'state.json',folder/'pause',folder/'checkpoints'
        self.source=Source(self.cache);self.source.tournament(details=False);self.source.league()
        # The archive a batch starts from: the public listing, with no competition checked yet.
        listing=Importer(Client(self.cache,offline=True));listing.catalog()
        with contextlib.redirect_stdout(io.StringIO()):listing.export(self.base)
        self.commands,self.errors=[],io.StringIO()
    def paths(self):
        return ['--output',str(self.out),'--plan',str(self.plan),'--checkpoint-dir',str(self.checkpoints),
                '--state',str(self.state),'--stop-file',str(self.pause)]
    def call(self,argv):
        printed=io.StringIO()
        with patch.object(sys,'argv',['batch_import.py',*argv]),contextlib.redirect_stdout(printed),contextlib.redirect_stderr(self.errors):
            batch_import.main()
        return printed.getvalue()
    def worker_process(self,command,**kwargs):
        """Stands in for the fresh interpreter: the worker command line main() built, run in this process."""
        script=str(Path(batch_import.__file__).resolve())
        if command[:3]!=[sys.executable,script,'--worker'] or '--offline' not in command:
            raise AssertionError(f'Unexpected process: {command}')
        self.commands.append(command)
        try:
            with patch.object(sys,'argv',[*command[1:],*self.paths()]):batch_import.main()
        except DataError:
            # An uncaught error ends a real worker with a traceback and a non-zero status.
            return types.SimpleNamespace(returncode=1,stderr=traceback.format_exc())
        return types.SimpleNamespace(returncode=0,stderr='')
    def run_batch(self,*options,offline=True,as_of=AS_OF):
        argv=['--base',str(self.base),'--cache',str(self.cache),*self.paths(),'--as-of',as_of,*options]
        if offline:argv.append('--offline')
        with patch.object(batch_import,'subprocess',types.SimpleNamespace(run=self.worker_process,PIPE=-1)):
            return self.call(argv)
    def worker(self,event,*options,offline=True,as_of=AS_OF):
        argv=['--worker',event,'--checkpoint-file',str(self.checkpoints/'one.json'),'--base',str(self.base),'--cache',str(self.cache),
              *self.paths(),'--as-of',as_of,'--compact-brackets','--skip-bracket-byes',*options]
        if offline:argv.append('--offline')
        return self.call(argv)
    def coverage(self):
        return json.loads((self.out/'provenance.json').read_text())['coverage']
    def progress(self):
        return json.loads(self.state.read_text())
    def test_offline_run_freezes_a_plan_checks_every_finished_competition_and_stages_the_archive(self):
        printed=self.run_batch()
        plan=json.loads(self.plan.read_text())
        self.assertEqual(([i['event'] for i in plan['queue']],plan['deferred']),
                         (['1','777'],[{'event':'3','season':'2025-26','end_date':'','reason':'undated'}]))
        self.assertEqual([line for line in printed.splitlines() if line.startswith(('START','CHECKPOINT'))],
                         ['START 1 2025-26','CHECKPOINT 1 1 / 2','START 777 2025-26','CHECKPOINT 777 2 / 2'])
        coverage=self.coverage();batch=coverage['batch']
        self.assertEqual(coverage['issues'],[])
        self.assertEqual((batch['processed_order'],batch['pending'],batch['failed'],batch['historical_complete']),(['1','777'],0,[],False))
        # A first check reads brackets compactly: the cache holds no bracket detail page, and the bye cost no request.
        checked=coverage['events']['1']
        self.assertEqual((checked['retrieval_mode'],checked['explicit_bracket_byes'],checked['adapter_sha256']),
                         ('compact_brackets_v2',1,batch_import.adapter_hash()))
        self.assertEqual(sorted(rows(self.out,'matches')),
                         ['ttscore-game-10','ttscore-game-11','ttscore-game-20','ttscore-game-22','ttscore-team-game-1'])
        self.assertEqual(sorted(rows(self.out,'doubles')),['ttscore-game-30','ttscore-team-game-2'])
        self.assertEqual(rows(self.out,'events')['ttscore-777']['type'],'league')  # learned by the check, kept on the listing
        athlete=rows(self.out,'players')['httf-111']
        self.assertEqual((athlete['name'],athlete['aliases']),('Testopoulos A','Test A'))  # first seen wins; the other is an alias
        state=self.progress()
        self.assertEqual((state['state'],state['counts']['matches'],state['coverage']['pending_events']),('batch_finished',5,[]))
        self.assertEqual(json.loads(printed.splitlines()[-1])['attempted'],2)
        self.assertNotIn('ttscore-game-10',(self.base/'matches.csv').read_text())  # the archive it started from is untouched
    def test_checked_competitions_are_not_retrieved_again_by_a_live_run(self):
        self.run_batch()
        staged,workers=(self.out/'provenance.json').read_bytes(),len(self.commands)
        shutil.rmtree(self.cache)  # nothing left to read from, and any request would hit the network guard
        printed=self.run_batch(offline=False)
        self.assertNotIn('START',printed)
        self.assertEqual(len(self.commands),workers)
        self.assertEqual((self.out/'provenance.json').read_bytes(),staged)
        self.assertEqual((self.progress()['state'],self.progress()['coverage']['pending']),('batch_finished',0))
    def test_pause_file_stops_before_the_next_competition_and_leaves_it_pending(self):
        self.pause.write_text('')
        printed=self.run_batch()
        state=self.progress()
        self.assertEqual((state['state'],state['coverage']['attempted'],state['coverage']['pending_events']),('batch_finished',0,['1','777']))
        self.assertEqual(self.commands,[])
        self.assertNotIn('START',printed)
        self.assertFalse(self.out.exists())
    def test_existing_plan_is_frozen_against_a_wider_scope_and_a_changed_listing(self):
        self.pause.write_text('');self.run_batch()  # freezes a plan without checking anything
        frozen=self.plan.read_bytes()
        with self.assertRaisesRegex(DataError,'Existing plan is frozen; use a new --plan path'):self.run_batch('--include-available')
        listing=self.base/'events.csv';listing.write_text(listing.read_text().replace('Open','Renamed'))
        with self.assertRaisesRegex(DataError,'Catalog differs from the frozen plan'):self.run_batch()
        self.assertEqual(self.plan.read_bytes(),frozen)
        self.assertEqual(self.commands,[])
    def test_limit_counts_newly_checked_competitions_and_priority_chooses_the_next(self):
        self.run_batch('--limit','1')
        batch=self.coverage()['batch']
        self.assertEqual((batch['processed_order'],batch['pending_events']),(['1'],['777']))
        self.assertEqual(self.progress()['state'],'batch_finished')
        self.run_batch('--limit','1','--priority','777')
        batch=self.coverage()['batch']
        self.assertEqual((batch['processed_order'],batch['pending_events']),(['1','777'],[]))
        self.assertEqual([command[3] for command in self.commands],['1','777'])  # the limit stopped before the earlier check was repeated
    def test_invalid_options_are_refused_before_a_plan_is_frozen(self):
        for options,message in ((('--limit','0'),'--limit must be positive'),
                                (('--skip-bracket-byes',),'Skipping bracket byes requires compact brackets')):
            with self.subTest(options=options):
                with self.assertRaises(SystemExit) as refusal:self.run_batch(*options)
                self.assertEqual(refusal.exception.code,2)
                self.assertIn(message,self.errors.getvalue())
        self.assertFalse(self.plan.exists() or self.state.exists())
    def test_failed_check_stops_the_run_and_keeps_what_was_already_staged(self):
        forget(self.cache,'/admin/ajax/team_games.php?game=201&customer=24')  # the league's score sheet was never retrieved
        with self.assertRaisesRegex(DataError,'Event 777 failed; completed exports are preserved'):self.run_batch()
        self.assertIn('Offline cache miss: GET /admin/ajax/team_games.php?game=201',self.errors.getvalue())
        state=self.progress()
        self.assertEqual((state['state'],state['event'],state['returncode']),('stopped_on_error','777',1))
        coverage=self.coverage()
        self.assertEqual((coverage['batch']['processed_order'],coverage['batch']['pending_events']),(['1'],['777']))
        self.assertNotIn('777',coverage['events'])
        self.assertEqual([p.name.split('-')[0] for p in self.checkpoints.iterdir()],['1'])
    def test_keep_going_sets_an_unreadable_competition_aside_and_checks_the_others(self):
        forget(self.cache,'/admin/ajax/team_games.php?game=201&customer=24')  # the league's score sheet was never retrieved
        printed=self.run_batch('--keep-going','--priority','777')  # the one that fails comes first
        self.assertIn('SET ASIDE 777 could not be read',printed)
        state=self.progress()
        self.assertEqual((state['state'],[x['event'] for x in state['set_aside']],state['set_aside'][0]['reason']),('batch_finished',['777'],'could not be read'))
        self.assertIn('Offline cache miss: GET /admin/ajax/team_games.php?game=201',state['set_aside'][0]['detail'])
        coverage=self.coverage()
        self.assertEqual((coverage['batch']['processed_order'],coverage['batch']['pending_events'],coverage['batch']['pending']),(['1'],['777'],1))
        self.assertNotIn('777',coverage['events'])
        self.assertIn('ttscore-game-10',rows(self.out,'matches'))  # the other competition was checked and exported
    def test_keep_going_with_nothing_readable_still_leaves_the_archive_it_started_from(self):
        forget(self.cache,'/admin/ajax/team_games.php?game=201&customer=24');forget(self.cache,'/customer/24/event/1')
        self.run_batch('--keep-going')
        state=self.progress()
        self.assertEqual((state['state'],sorted(x['event'] for x in state['set_aside']),state['coverage']['pending']),('batch_finished',['1','777'],2))
        self.assertEqual((rows(self.out,'matches'),self.coverage()['batch']['pending_events']),({},['1','777']))
    def test_keep_going_leaves_a_competition_whose_published_result_changed_exactly_as_published(self):
        self.run_batch('--limit','1')
        self.source.group_results(('10','25-11-08','Testopoulos A. - Test B.','11-5 5-11 11-5 11-5','3-1'),*Source.GROUP[1:])
        self.run_batch('--keep-going')
        state=self.progress()
        self.assertEqual((state['state'],[x['event'] for x in state['set_aside']]),('batch_finished',['1']))
        self.assertIn('published matches record ttscore-game-10 differs at the source',state['set_aside'][0]['reason'])
        self.assertEqual(rows(self.out,'matches')['ttscore-game-10']['score2'],'0')  # as published, not as the source now shows it
        # Its earlier check under this plan stands; the competition after it was still checked.
        self.assertEqual(self.coverage()['batch']['processed_order'],['1','777'])
        self.assertIn('ttscore-game-201',rows(self.out,'fixtures'))
    def test_published_result_that_changed_at_the_source_stops_the_run_until_a_reviewer_accepts_it(self):
        self.run_batch('--limit','1')
        self.assertEqual(rows(self.out,'matches')['ttscore-game-10']['score2'],'0')
        self.source.group_results(('10','25-11-08','Testopoulos A. - Test B.','11-5 5-11 11-5 11-5','3-1'),*Source.GROUP[1:])
        with self.assertRaisesRegex(DataError,'Event 1: published matches record ttscore-game-10 differs at the source'):
            self.run_batch('--limit','1')
        state=self.progress()
        self.assertEqual((state['state'],state['event']),('stopped_on_error','1'))
        self.assertIn('accepted_source_changes',state['reason'])
        self.assertEqual(rows(self.out,'matches')['ttscore-game-10']['score2'],'0')
        plan=json.loads(self.plan.read_text());plan['accepted_source_changes']=['ttscore-game-10']
        self.plan.write_text(json.dumps(plan))
        self.run_batch('--limit','1')
        self.assertEqual(rows(self.out,'matches')['ttscore-game-10']['score2'],'1')
        self.assertEqual(self.progress()['state'],'batch_finished')
    def test_open_competition_is_checked_only_through_the_cutoff(self):
        self.source.tournament()  # a result after the cutoff is not taken from the bracket, so its detail page is read
        self.run_batch('--include-available','--priority','1','--limit','1',as_of='2025-11-08')
        plan=json.loads(self.plan.read_text())
        self.assertEqual([(i['event'],i['scope'],i['date_status']) for i in plan['queue']],
                         [('3','available_results','undated'),('1','available_results','ongoing'),('777','available_results','ongoing')])
        self.assertTrue(plan['include_available_results'])
        coverage=self.coverage();record=coverage['events']['1']
        self.assertEqual((record['scope'],record['snapshot_date'],record['date_status'],record['status']),
                         ('available_results','2025-11-08','ongoing','partial'))
        self.assertEqual(sorted(rows(self.out,'matches')),['ttscore-game-10','ttscore-game-11'])
        self.assertEqual([(i['reason'],i['game'],i['date']) for i in coverage['issues']],
                         [('result_after_snapshot_cutoff','20','2025-11-09'),('result_after_snapshot_cutoff','22','2025-11-09')])
        self.assertEqual(coverage['batch']['pending_events'],['3','777'])
    def test_worker_reuses_a_checkpoint_only_for_the_same_cutoff(self):
        lines=[json.loads(line) for line in self.worker('1').splitlines()]
        self.assertEqual([(line['phase'],line['category']) for line in lines[:3]],[('groups','Men'),('groups','Men Doubles'),('knockout','Men')])
        self.assertEqual((lines[-1]['singles'],lines[-1]['retrieval_mode']),(4,'compact_brackets_v2'))
        checkpoint=self.checkpoints/'one.json';saved=checkpoint.read_bytes()
        self.assertEqual(json.loads(self.worker('1',offline=False)),{'event':'1','checkpoint':'reused'})
        self.assertEqual(checkpoint.read_bytes(),saved)
        # Another cutoff is another check: read again (here wholly from the cache) and saved for that cutoff.
        self.worker('1',offline=False,as_of='2026-11-27')
        self.assertEqual(json.loads(checkpoint.read_text())['as_of'],'2026-11-27')
    def test_worker_refuses_an_event_that_is_not_in_the_listing(self):
        with self.assertRaisesRegex(DataError,'Unknown catalog event'):self.worker('999')
        self.assertFalse(self.checkpoints.exists())

if __name__=='__main__':unittest.main()
