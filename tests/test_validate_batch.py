"""Release audit rejects lost history, misleading scope and changed evidence."""
import contextlib
import copy
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import validate_batch
from validate_batch import audit, audit_cache, replay_archive, sha256
from batch_import import batch_coverage, make_plan, merge_event, plan_digest
from historical import History, restore_base
from import_csv import ROOT, TYPES, DataError


class ReleaseAuditTests(unittest.TestCase):
    def sample(self):
        baseline = {k:[] for k in TYPES}
        baseline['matches'] = [{'id':'old', 'event_id':'ttscore-1', 'score1':3}]
        baseline['players'] = [{'id':'p1', 'name':'Athlete', 'aliases':'Earlier Name'}]
        baseline['meta'] = {'provenance':{'requests':{}}}
        current = copy.deepcopy(baseline)
        current['matches'].append({'id':'new', 'event_id':'ttscore-2', 'score1':3})
        current['players'][0]['aliases'] += '|Another Name'
        plan = {'queue':[{'event':'2'},{'event':'3'}], 'deferred':[], 'as_of':'2026-11-20'}
        imp = History(None)
        imp.coverage['events'] = {'2':{'singles':1,'doubles':0,'fixtures':0,'issues':0,'categories_visited':1,'categories_selected':1,'categories_discovered':1,'historical_complete':False}}
        batch_coverage(imp, plan)
        current['meta'] = {'provenance':{'coverage':imp.coverage,'requests':{}}, 'season_coverage':{},'dataset_sha256':'test'}
        return current, baseline, plan

    def test_partial_release_requires_explicit_flag(self):
        current, baseline, plan = self.sample()
        with self.assertRaisesRegex(DataError, 'remain unchecked'):
            audit(current, baseline, plan)
        result = audit(current, baseline, plan, allow_pending=True)
        self.assertEqual(result['baseline_preserved']['matches'],1)
        self.assertEqual(result['pending'],1)
        self.assertFalse(result['historical_complete'])

    def test_lost_or_changed_existing_result_is_rejected(self):
        for change in ('drop','score'):
            with self.subTest(change=change):
                current, baseline, plan = self.sample()
                if change=='drop':current['matches'].pop(0)
                else:current['matches'][0]['score1']=2
                with self.assertRaisesRegex(DataError, 'Baseline matches record'):
                    audit(current, baseline, plan, allow_pending=True)

    def test_misleading_scope_or_counts_are_rejected(self):
        for change in ('pending','results','complete'):
            with self.subTest(change=change):
                current, baseline, plan = self.sample()
                coverage=current['meta']['provenance']['coverage']
                if change=='pending':coverage['batch']['pending']=0
                elif change=='results':coverage['events']['2']['singles']=2
                else:coverage['historical_complete']=True
                with self.assertRaises(DataError):
                    audit(current, baseline, plan, allow_pending=True)

    def test_uncheckpointed_results_cannot_enter_release(self):
        current, baseline, plan=self.sample()
        current['matches'].append({'id':'unchecked','event_id':'ttscore-3','score1':3})
        with self.assertRaisesRegex(DataError,'unchecked competition'):
            audit(current, baseline, plan, allow_pending=True)

    def test_replay_order_cannot_omit_or_repeat_checked_events(self):
        for order in ([],['2','2'],['3']):
            current, baseline, plan=self.sample()
            current['meta']['provenance']['coverage']['batch']['processed_order']=order
            with self.subTest(order=order), self.assertRaisesRegex(DataError,'Processed event order'):
                audit(current,baseline,plan,allow_pending=True)

    def test_active_event_requires_partial_scope_and_rejects_future_results(self):
        current,baseline,plan=self.sample()
        plan['queue'][0].update(scope='available_results',date_status='ongoing')
        coverage=current['meta']['provenance']['coverage']
        coverage['events']['2'].update(scope='available_results',date_status='ongoing',snapshot_date=plan['as_of'],status='partial')
        coverage['batch']['plan_sha256']=sha256((json.dumps(plan,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode())
        current['matches'][-1]['date']=plan['as_of']
        audit(current,baseline,plan,allow_pending=True)
        current['matches'][-1]['date']='2026-11-21'
        with self.assertRaisesRegex(DataError,'after snapshot cutoff'):audit(current,baseline,plan,allow_pending=True)
        current['matches'][-1]['date']=plan['as_of'];coverage['events']['2']['status']='public_views_traversed'
        with self.assertRaisesRegex(DataError,'partial scope'):audit(current,baseline,plan,allow_pending=True)

    def test_deferred_event_cannot_silently_gain_results(self):
        current,baseline,plan=self.sample()
        plan['deferred']=[{'event':'4','reason':'not_started_by_cutoff'}]
        current['meta']['provenance']['coverage']['batch']['deferred']=plan['deferred']
        current['meta']['provenance']['coverage']['batch']['plan_sha256']=sha256((json.dumps(plan,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode())
        current['matches'].append({'id':'future','event_id':'ttscore-4','score1':3})
        with self.assertRaisesRegex(DataError,'unchecked competition'):audit(current,baseline,plan,allow_pending=True)

    def test_cache_must_match_published_response_hash(self):
        request={'url':'https://app.ttscore.io/robots.txt','method':'GET','form':None}
        key=sha256(json.dumps(request,sort_keys=True).encode())
        body=b'User-agent: *\nAllow: /\n'
        metadata={'request':request,'sha256':sha256(body),'bytes':len(body)}
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            (cache/f'{key}.json').write_text(json.dumps(metadata))
            (cache/f'{key}.body').write_bytes(body)
            self.assertEqual(audit_cache({key:metadata},cache),1)
            (cache/f'{key}.body').write_bytes(body+b'changed')
            with self.assertRaisesRegex(DataError,'differs'):
                audit_cache({key:metadata},cache)

    def test_cached_evidence_must_be_filed_under_the_hash_of_its_request(self):
        request={'url':'https://app.ttscore.io/robots.txt','method':'GET','form':None}
        body=b'User-agent: *\nAllow: /\n'
        metadata={'request':request,'sha256':sha256(body),'bytes':len(body)}
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            (cache/'elsewhere.json').write_text(json.dumps(metadata))
            (cache/'elsewhere.body').write_bytes(body)
            with self.assertRaisesRegex(DataError,'Invalid request identity: elsewhere'):
                audit_cache({'elsewhere':metadata},cache)

    def test_coverage_recorded_under_another_plan_is_rejected(self):
        current, baseline, plan = self.sample()
        plan['as_of'] = '2026-11-21'  # the plan was edited after the batch ran
        with self.assertRaisesRegex(DataError, 'does not match the frozen import plan'):
            audit(current, baseline, plan, allow_pending=True)

    def test_navigation_may_establish_an_event_type_but_no_other_listing_field_may_change(self):
        current, baseline, plan = self.sample()
        baseline['events'] = [{'id':'ttscore-2', 'name':'Open', 'type':''}]
        current['events'] = [{'id':'ttscore-2', 'name':'Open', 'type':'league'}]
        self.assertEqual(audit(current, baseline, plan, allow_pending=True)['baseline_preserved']['events'], 1)
        current['events'][0]['name'] = 'Renamed'
        with self.assertRaisesRegex(DataError, r'Baseline events record changed: ttscore-2\.name'):
            audit(current, baseline, plan, allow_pending=True)

    def test_a_plan_that_queues_an_event_twice_is_rejected(self):
        current, baseline, plan = self.sample()
        plan['queue'].append({'event':'2'})
        current['meta']['provenance']['coverage']['batch']['plan_sha256'] = plan_digest(plan)
        with self.assertRaisesRegex(DataError, 'Duplicate event in import plan'):
            audit(current, baseline, plan, allow_pending=True)

    def test_deferred_listings_must_be_the_ones_the_plan_froze(self):
        current, baseline, plan = self.sample()
        current['meta']['provenance']['coverage']['batch']['deferred'] = [{'event':'4', 'reason':'undated'}]
        with self.assertRaisesRegex(DataError, 'Deferred scope changed'):
            audit(current, baseline, plan, allow_pending=True)

    def test_a_failed_event_blocks_the_release_whether_or_not_the_batch_lists_it(self):
        # Recorded by both, left out of the batch's list, and listed by the batch alone.
        for status, listed in (('source_access_failed', ['2']), ('validation_failed', []), ('partial', ['2'])):
            with self.subTest(status=status, listed=listed):
                current, baseline, plan = self.sample()
                coverage = current['meta']['provenance']['coverage']
                coverage['events']['2']['status'] = status
                coverage['batch']['failed'] = listed
                with self.assertRaisesRegex(DataError, 'unresolved retrieval or validation failures'):
                    audit(current, baseline, plan, allow_pending=True)

    def test_an_event_record_must_agree_with_its_issues_and_category_traversal(self):
        current, baseline, plan = self.sample()
        coverage = current['meta']['provenance']['coverage']
        coverage['issues'].append({'event':'2', 'reason':'walkover'})
        coverage['events']['2']['issues'] = 1
        self.assertEqual(audit(current, baseline, plan, allow_pending=True)['issues_by_reason'], {'walkover':1})
        for change, refusal in (('issue', 'issue count disagrees with review records'), ('complete', 'unsupported completeness claim'),
                                ('visited', 'inconsistent category traversal'), ('selected', 'inconsistent category traversal')):
            with self.subTest(change=change):
                current, baseline, plan = self.sample()
                coverage = current['meta']['provenance']['coverage']
                record = coverage['events']['2']
                if change=='issue':coverage['issues'].append({'event':'2', 'reason':'walkover'})
                elif change=='complete':record['historical_complete'] = True
                elif change=='visited':record['categories_visited'] = 2
                else:record['categories_selected'] = 2
                with self.assertRaisesRegex(DataError, 'Event 2: '+refusal):
                    audit(current, baseline, plan, allow_pending=True)

    def test_one_game_cannot_be_published_as_both_singles_and_doubles(self):
        current, baseline, plan = self.sample()
        current['doubles'].append({'id':'new', 'event_id':'ttscore-2'})
        current['meta']['provenance']['coverage']['events']['2']['doubles'] = 1
        with self.assertRaisesRegex(DataError, 'Game IDs overlap between matches and doubles'):
            audit(current, baseline, plan, allow_pending=True)


# A small archive on disk, for the replay and for the commands that audit and release one.
SOURCE = 'https://app.ttscore.io'
AS_OF = '2026-11-20'
EARLIER, FINISHED, OPEN, LATER = '990000', '990001', '990002', '990003'  # far from any real listing
ATHLETES = {'httf-101':'Athlete One', 'httf-102':'Athlete Two'}
COMPLETE = {'retrieval_mode':'compact_brackets_v2'}
PARTIAL = {'retrieval_mode':'compact_brackets_v1', 'scope':'available_results', 'snapshot_date':AS_OF,
           'date_status':'ongoing', 'status':'partial'}


class Records:
    """A collector's client where only its log of requests is needed."""
    def __init__(self, records=()):
        self.records = dict(records)


def quietly(action, *args):
    """An export prints its row counts; keep them out of the test output."""
    with contextlib.redirect_stdout(io.StringIO()):
        return action(*args)


def cached(cache, path, text):
    """Store one response the way the collector's client caches it. Returns its key and its published record."""
    request = {'url':SOURCE+path, 'method':'GET', 'form':None}
    key, body = sha256(json.dumps(request, sort_keys=True).encode()), text.encode()
    record = {'request':request, 'retrieved_at':AS_OF+'T07:00:00+00:00', 'sha256':sha256(body), 'bytes':len(body), 'status':200}
    cache.mkdir(parents=True, exist_ok=True)
    (cache/f'{key}.body').write_bytes(body)
    (cache/f'{key}.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
    return key, record


def singles(event, game, date, sets, source):
    return {'id':'ttscore-game-'+game, 'event_id':'ttscore-'+event, 'date':date, 'player1_id':'httf-101', 'player2_id':'httf-102',
            'status':'completed', 'winner_id':'httf-101' if int(sets[0])>int(sets[1]) else 'httf-102', 'score1':sets[0], 'score2':sets[1],
            'best_of':'5', 'source_url':f'{SOURCE}/customer/24/event/{event}', 'source_id':source}


def traversed(games, **extra):
    return {'singles':games, 'doubles':0, 'fixtures':0, 'issues':0, 'categories_discovered':1, 'categories_selected':1,
            'categories_visited':1, 'historical_complete':False, 'status':'public_views_traversed', **extra}


def checkpoint(cache, event, games, adapter='adapter-v1', **record):
    """What a worker leaves for one competition: its rows, its coverage record and the requests behind them.

    games: [(game, date, (sets won by athlete 101, sets won by athlete 102))]
    """
    page, evidence = cached(cache, f'/customer/24/event/{event}', f'results of event {event}')
    rows = [singles(event, game, date, sets, page) for game, date, sets in games]
    players = {ident:{'id':ident, 'name':name, 'aliases':'', 'source_id':page, 'identity_basis':'federation_registration'}
               for ident, name in ATHLETES.items()}
    return {'event':event, 'adapter_sha256':adapter, 'requests':{page:evidence},
            'data':{'events':{'ttscore-'+event:{'id':'ttscore-'+event, 'type':'tournament'}}, 'players':players,
                    'matches':{row['id']:row for row in rows}},
            'coverage':{'events':{event:traversed(len(rows), **record)}, 'issues':[]}}


def staged(baseline, plan, checkpoints, folder):
    """Export what the collector stages: the baseline with each checkpoint merged, in the order given."""
    archive = History(Records())
    restore_base(archive, baseline)
    batch_coverage(archive, plan)
    for event, saved in checkpoints.items():
        merge_event(archive, json.loads(json.dumps(saved)), event, set(plan.get('accepted_source_changes', [])))
        batch_coverage(archive, plan)
    quietly(archive.export, folder)
    return folder


class Archive:
    """A small archive in a temp folder, put together with the collector's own steps.

    The baseline lists four competitions and already publishes one result. Its plan queues
    one finished competition and one still in progress, and defers one that has not started.
    `checkpoints` holds what a worker leaves for each queued competition, `stage` the export
    the collector makes from them, and `cache` every response the archive cites.
    """
    def __init__(self, root):
        self.root = root
        self.cache, self.baseline, self.stage, self.plan_path = root/'cache', root/'baseline', root/'stage', root/'plan.json'
        self.listing, evidence = cached(self.cache, '/customer_events.php?customer=24', 'four listed competitions')
        published = History(Records({self.listing:evidence}))
        for event, name, start, end in ((EARLIER, 'Summer Open', '2026-06-06', '2026-06-07'), (FINISHED, 'Autumn Open', '2026-10-10', '2026-10-11'),
                                        (OPEN, 'Winter League', '2026-09-01', '2027-03-01'), (LATER, 'Spring Cup', '2027-03-13', '2027-03-14')):
            published.put('events', {'id':'ttscore-'+event, 'name':name, 'season':'2026-27', 'start_date':start, 'end_date':end,
                                     'source_url':f'{SOURCE}/customer/24/event/{event}', 'source_id':self.listing})
        published.data['events']['ttscore-'+EARLIER]['type'] = 'tournament'
        for ident, name in ATHLETES.items():
            published.player(ident.removeprefix('httf-'), name, '', self.listing)
        # An earlier spelling, kept as an alias. It also keeps the aliases column in use: a column that is
        # empty in every row is dropped when an export is restored and exported again.
        published.player('102', 'A. Two', '', self.listing)
        published.put('matches', singles(EARLIER, '0', '2026-06-06', ('3', '0'), self.listing))
        published.coverage['event_catalog'] = {'status':'reconciled_public_listing', 'count':4}
        published.coverage['events'] = {EARLIER:traversed(1)}
        quietly(published.export, self.baseline)
        self.plan = make_plan(self.baseline, AS_OF, include_available=True)
        self.plan_path.write_text(json.dumps(self.plan, ensure_ascii=False, sort_keys=True, indent=2)+'\n')
        self.checkpoints = {FINISHED:checkpoint(self.cache, FINISHED, [('1', '2026-10-10', ('3', '1'))], **COMPLETE),
                            OPEN:checkpoint(self.cache, OPEN, [('2', '2026-11-14', ('2', '3'))], **PARTIAL)}
        self.collect(FINISHED, OPEN)

    def collect(self, *events):
        """Stage the archive as the collector leaves it after checking these competitions in this order."""
        return staged(self.baseline, self.plan, {event:self.checkpoints[event] for event in events}, self.stage)


class Workers:
    """Stands in for the processes a replay starts.

    Each one must be the collector's own offline worker, for a competition of this archive,
    reading from inside the temp folder. It is answered with the checkpoint that competition's
    cached pages give, or with the failure named for it. Anything else is refused.
    """
    def __init__(self, archive):
        self.root, self.checkpoints, self.failures, self.calls = archive.root, dict(archive.checkpoints), {}, []

    def __call__(self, command, **options):
        command = [str(part) for part in command]
        event, named, flags = ''.join(command[3:4]), dict(zip(command[4:12:2], command[5:12:2])), command[12:]
        inside = all(self.root in Path(named.get(option, '/')).parents for option in ('--base', '--cache'))
        if (command[:3] != [sys.executable, str(ROOT/'scripts'/'batch_import.py'), '--worker'] or event not in self.checkpoints
                or list(named) != ['--base', '--cache', '--checkpoint-file', '--as-of'] or not inside or '--offline' not in flags):
            raise AssertionError(f'A replay may only start an offline worker on this archive, not {command}')
        self.calls.append({'event':event, 'base':named['--base'], 'cache':named['--cache'], 'as_of':named['--as-of'], 'flags':flags})
        if event in self.failures:
            return subprocess.CompletedProcess(command, 1, '', self.failures[event])
        Path(named['--checkpoint-file']).write_text(json.dumps(self.checkpoints[event]))
        return subprocess.CompletedProcess(command, 0, '', '')


def no_network(*args, **kwargs):
    raise AssertionError('A test tried to reach the network')


def prepared(test):
    """Give a test a fresh archive, and fence the process and network boundaries for as long as it runs."""
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    test.archive = Archive(Path(folder.name))
    test.workers = Workers(test.archive)
    for target, fake in (('subprocess.run', test.workers), ('urllib.request.OpenerDirector.open', no_network)):
        fence = patch(target, fake)
        fence.start()
        test.addCleanup(fence.stop)


def run(main, *arguments, log=None):
    """Call a script's main() in this process as its command line would. Returns what it printed."""
    out = io.StringIO()
    with patch.object(sys, 'argv', ['script', *map(str, arguments)]), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(io.StringIO() if log is None else log):
        main()
    return out.getvalue()


class ReplayTests(unittest.TestCase):
    def setUp(self):
        prepared(self)

    def replay(self, stage, baseline, plan):
        log = io.StringIO()
        with contextlib.redirect_stderr(log):
            return replay_archive(stage, baseline, plan, self.archive.cache), log.getvalue()

    def test_each_checked_competition_is_rebuilt_offline_in_the_order_the_release_recorded(self):
        a = self.archive
        a.collect(OPEN, FINISHED)  # the open league was given priority
        count, log = self.replay(a.stage, a.baseline, a.plan)
        self.assertEqual(count, 2)
        self.assertEqual([(call['event'], call['flags']) for call in self.workers.calls],
                         [(OPEN, ['--offline', '--available-results', '--compact-brackets']),
                          (FINISHED, ['--offline', '--compact-brackets', '--skip-bracket-byes'])])
        self.assertEqual({(call['base'], call['cache'], call['as_of']) for call in self.workers.calls},
                         {(str(a.baseline), str(a.cache), AS_OF)})
        self.assertLess(log.index(f'REPLAY 1/2: {OPEN}'), log.index(f'REPLAY 2/2: {FINISHED}'))

    def test_a_release_the_cached_source_no_longer_reproduces_is_refused(self):
        a = self.archive
        rescored = checkpoint(a.cache, FINISHED, [('1', '2026-10-10', ('1', '3'))], **COMPLETE)
        readapted = checkpoint(a.cache, FINISHED, [('1', '2026-10-10', ('3', '1'))], adapter='adapter-v2', **COMPLETE)
        for change, saved, differing in (('rows', rescored, 'matches.csv'), ('record', readapted, 'provenance.json')):
            with self.subTest(change=change):
                self.workers.checkpoints[FINISHED] = saved
                with self.assertRaisesRegex(DataError, 'Offline replay differs from release: '+differing):
                    self.replay(a.stage, a.baseline, a.plan)

    def test_a_competition_that_cannot_be_read_from_the_cache_stops_the_replay(self):
        a = self.archive
        self.workers.failures[FINISHED] = f'SourceAccessError: Offline cache miss: GET /customer/24/event/{FINISHED} None'
        with self.assertRaisesRegex(DataError, f'Cached replay failed for event {FINISHED}: .*Offline cache miss'):
            self.replay(a.stage, a.baseline, a.plan)
        self.assertEqual([call['event'] for call in self.workers.calls], [FINISHED])  # no later competition was started

    def test_a_refresh_replays_the_competition_it_checked_again(self):
        a = self.archive
        plan = {'schema_version':3, 'kind':'refresh', 'as_of':'2026-11-27', 'created_at':'2026-11-27T06:00:00+00:00',
                'queue':[{**a.plan['queue'][1], 'recheck':True}], 'deferred':a.plan['deferred'],
                'catalog_changes':{'added':[], 'changed':[]}, 'accepted_source_changes':[]}
        again = checkpoint(a.cache, OPEN, [('2', '2026-11-14', ('2', '3')), ('3', '2026-11-21', ('3', '0'))],
                           scope='available_results', snapshot_date='2026-11-27', date_status='ongoing', status='partial')
        refreshed = staged(a.stage, plan, {OPEN:again}, a.root/'refreshed')  # last week's release is this week's baseline
        self.workers.checkpoints = {OPEN:again}
        count, _ = self.replay(refreshed, a.stage, plan)
        self.assertEqual(count, 1)  # the finished competition already in the archive is not read again
        self.assertEqual([(call['event'], call['base'], call['as_of'], call['flags']) for call in self.workers.calls],
                         [(OPEN, str(a.stage), '2026-11-27', ['--offline', '--available-results'])])


class AuditCommandTests(unittest.TestCase):
    """validate_batch.py as it is run: every folder is named, so nothing of the checkout is audited."""

    def setUp(self):
        prepared(self)

    def audit(self, *options, log=None):
        a = self.archive
        return run(validate_batch.main, '--input', a.stage, '--baseline', a.baseline, '--plan', a.plan_path, *options, log=log)

    def test_a_finished_batch_is_reported_without_cache_checks_unless_asked(self):
        report = json.loads(self.audit())
        self.assertEqual((report['eligible'], report['checked'], report['pending'], report['deferred']), (2, 2, 0, 1))
        self.assertEqual((report['counts']['matches'], report['baseline_preserved']['matches']), (3, 1))
        self.assertNotIn('source_responses_verified', report)
        self.assertNotIn('offline_replayed_competitions', report)
        self.assertEqual(self.workers.calls, [])

    def test_the_cache_is_verified_and_replayed_on_request_and_the_report_saved(self):
        a = self.archive
        saved = a.root/'reports'/'audit.json'
        printed = self.audit('--cache', a.cache, '--replay', '--output', saved)
        self.assertEqual(saved.read_text(), printed)
        report = json.loads(printed)
        self.assertEqual((report['source_responses_verified'], report['offline_replayed_competitions']), (3, 2))
        self.assertEqual(report['dataset_sha256'], validate_batch.build(a.stage, ROOT/'data'/'verified_events.json')['meta']['dataset_sha256'])

    def test_evidence_may_sit_in_an_older_cache_folder_only_when_that_folder_is_listed(self):
        a = self.archive
        older = a.root/'older-cache'
        older.mkdir()
        for suffix in ('json', 'body'):
            (a.cache/f'{a.listing}.{suffix}').rename(older/f'{a.listing}.{suffix}')
        report = json.loads(self.audit('--cache', a.cache, older, '--replay'))
        self.assertEqual((report['source_responses_verified'], report['offline_replayed_competitions']), (3, 2))
        self.assertEqual({call['cache'] for call in self.workers.calls}, {str(a.cache)})  # only the first folder is replayed
        with self.assertRaisesRegex(DataError, 'Source cache differs from published evidence: '+a.listing):
            self.audit('--cache', a.cache)

    def test_an_entry_that_cannot_be_read_is_not_evidence_and_the_next_folder_is_asked(self):
        a = self.archive
        cited = json.loads((a.stage/'provenance.json').read_text())['requests']
        intact = a.root/'intact-cache'
        shutil.copytree(a.cache, intact)
        record, page = a.cache/f'{a.listing}.json', a.cache/f'{a.listing}.body'
        for damage, harm in (('the page is gone', page.unlink), ('the record is cut short', lambda: record.write_text('{"request": '))):
            harm()
            with self.subTest(damage=damage):
                with self.assertRaisesRegex(DataError, 'Source cache differs from published evidence: '+a.listing):
                    audit_cache(cited, a.cache)
                self.assertEqual(audit_cache(cited, [a.cache, intact]), 3)

    def test_replay_without_a_cache_is_refused_as_a_usage_error(self):
        log = io.StringIO()
        with self.assertRaises(SystemExit) as stopped:
            self.audit('--replay', log=log)
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn('--replay requires --cache', log.getvalue())
        self.assertEqual(self.workers.calls, [])

    def test_an_intermediate_checkpoint_is_audited_only_with_allow_pending(self):
        a = self.archive
        a.collect(FINISHED)
        saved = a.root/'audit.json'
        with self.assertRaisesRegex(DataError, '1 eligible competitions remain unchecked'):
            self.audit('--cache', a.cache, '--replay', '--output', saved)
        self.assertFalse(saved.exists())
        report = json.loads(self.audit('--cache', a.cache, '--replay', '--allow-pending'))
        self.assertEqual((report['checked'], report['pending'], report['offline_replayed_competitions']), (1, 1, 1))
        self.assertEqual(report['source_responses_verified'], 2)  # the open league's page is not cited yet


if __name__=='__main__':unittest.main()
