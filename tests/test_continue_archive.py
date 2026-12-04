import argparse
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from batch_import import adapter_hash  # noqa: E402
import continue_archive  # noqa: E402


class TransientFailureTests(unittest.TestCase):
    def test_source_outages_are_retried(self):
        for text in ('urllib.error.HTTPError: HTTP Error 521: <none>',
                     'urllib.error.HTTPError: HTTP Error 429: Too Many Requests',
                     'ttscore.SourceAccessError: Network retrieval failed: /rounds_schedule2.php',
                     'ttscore.SourceAccessError: Server requests a longer pause; retry later',
                     'TimeoutError: The read operation timed out',
                     'http.client.RemoteDisconnected: Remote end closed connection without response'):
            self.assertTrue(continue_archive.transient_failure(text), text)

    def test_data_and_policy_failures_need_review(self):
        for text in ("import_csv.DataError: Fixture ttscore-game-270056: identical clubs",
                     'ttscore.SourceAccessError: Corrupt cache: abc123',
                     'ttscore.SourceAccessError: robots.txt disallows /rounds_schedule2.php',
                     'urllib.error.HTTPError: HTTP Error 404: Not Found',
                     'import_csv.DataError: Event 884 failed; completed exports are preserved.'):
            self.assertFalse(continue_archive.transient_failure(text), text)

    def test_supervisor_is_outside_the_adapter_fingerprint(self):
        # Editing the supervisor must never force already checked events to be re-normalized.
        source = (Path(__file__).resolve().parents[1] / 'scripts' / 'batch_import.py').read_text()
        self.assertNotIn('continue_archive', source)
        self.assertTrue(adapter_hash())


class StagingTests(unittest.TestCase):
    """A batch is staged on develop; only a release moves the public site."""

    def publish_with(self, answers):
        calls = []
        def run(*args, output=False):
            calls.append(args)
            return answers.get(args[1:3], '')
        with patch.object(continue_archive, 'run', run):
            with self.assertRaises(RuntimeError) as stopped:
                continue_archive.publish(50)
        return str(stopped.exception), calls

    def test_a_batch_is_staged_only_from_a_checkout_at_the_staging_branch(self):
        here = {('remote', 'get-url'): continue_archive.REMOTE, ('rev-parse', 'HEAD'): 'aaa', ('rev-parse', 'origin/develop'): 'bbb'}
        reason, calls = self.publish_with(here)
        self.assertEqual(reason, 'Checkout is not at origin/develop')
        self.assertIn(('git', 'fetch', 'origin', 'develop'), calls)
        dirty = {**here, ('rev-parse', 'origin/develop'): 'aaa', ('status', '--porcelain'): ' M src/app.js'}
        self.assertEqual(self.publish_with(dirty)[0], 'Working tree needs review before staging')
        self.assertEqual(self.publish_with({('remote', 'get-url'): 'https://example.invalid/other.git'})[0], 'Remote changed')

    def test_nothing_is_pushed_to_the_public_branch(self):
        source = Path(continue_archive.__file__).read_text()
        self.assertIn("run('git','push','origin','HEAD:'+STAGING_BRANCH)", source)
        self.assertNotIn("'origin','main'", source)
        self.assertEqual((continue_archive.STAGING_BRANCH, continue_archive.VALIDATION), ('develop', 'Validate archive'))


class Project:
    """A temporary stand-in for the checkout. The supervisor's files, its commands and its clock all point here,
    so a test can neither write into the real capture folder nor start, push or wait for anything real."""

    def __init__(self, case):
        folder = tempfile.TemporaryDirectory()
        case.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.capture = self.root/'capture'
        (self.capture/'batch-imports').mkdir(parents=True)
        (self.root/'data').mkdir()
        self.clock, self.naps, self.commands, self.printed = 0, [], [], io.StringIO()
        self.on_nap = lambda: None
        files = {'ROOT': self.root, 'CAPTURE': self.capture, 'STOP': self.capture/'stop-all-imports', 'PAUSE': self.capture/'pause-import',
                 'STATE': self.capture/'supervisor-state.json', 'PROGRESS': self.capture/'batch-progress.log',
                 'SUPERVISOR_PID': self.capture/'supervisor-pid.txt', 'COLLECTOR_PID': self.capture/'collector-pid.txt'}
        stand_ins = [patch.object(continue_archive, name, value) for name, value in files.items()]
        stand_ins += [patch.object(continue_archive.time, 'sleep', self.nap), patch.object(continue_archive.time, 'monotonic', lambda: self.clock),
                      patch.object(continue_archive.subprocess, 'run', self.refuse), patch.object(continue_archive.subprocess, 'Popen', self.refuse),
                      patch.object(continue_archive.os, 'chdir', lambda folder: self.commands.append(('chdir', folder))),
                      patch.object(sys, 'stdout', self.printed)]
        for stand_in in stand_ins:
            stand_in.start()
            case.addCleanup(stand_in.stop)

    def nap(self, seconds):
        self.naps.append(seconds)
        self.clock += seconds
        self.on_nap()

    def refuse(self, command, *args, **kwargs):
        raise AssertionError(f'unexpected command: {command}')  # fail closed: nothing real may run

    def write(self, path, value):
        target = self.root/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value))

    def read(self, path):
        return json.loads((self.root/path).read_text())

    def phases(self):
        return [json.loads(line)['phase'] for line in self.printed.getvalue().splitlines()]

    def collector_state(self, state, attempted):
        self.write('capture/batch-state.json', {'state': state, 'coverage': {'attempted': attempted}})

    def queue(self, waiting, done=()):
        self.write('data/import-plan.json', {'queue': [{'event': event, 'season': season} for event, season in waiting]})
        self.write('capture/batch-imports/provenance.json', {'coverage': {'batch': {'processed_order': list(done)}}})


class QueueTests(unittest.TestCase):
    def test_the_next_batch_takes_turns_between_seasons_and_skips_what_is_checked(self):
        project = Project(self)
        project.queue([('e1', '2025-26'), ('e2', '2025-26'), ('e3', '2025-26'), ('e4', '2023-24'), ('e5', '2024-25'), ('e6', '2023-24')], done=['e1'])
        self.assertEqual([item['event'] for item in continue_archive.next_batch(4)], ['e4', 'e5', 'e2', 'e6'])
        self.assertEqual(project.read('capture/active-priorities.json'), ['e4', 'e5', 'e2', 'e6'])
        self.assertEqual({key: value for key, value in project.read('capture/next-batch.json').items() if key != 'selected'},
                         {'starting_checked': 1, 'limit': 4})
        project.queue([('e1', '2025-26')], done=['e1'])
        self.assertEqual(continue_archive.next_batch(4), [], 'a queue that is all checked gives an empty batch')

    def test_a_wait_ends_early_when_a_stop_or_pause_file_appears(self):
        project = Project(self)
        self.assertTrue(continue_archive.pause_for(60))
        self.assertEqual(project.naps, [5]*12, 'the files are looked for every five seconds')
        project.on_nap = lambda: (project.capture/'pause-import').touch()
        self.assertFalse(continue_archive.pause_for(600))
        self.assertEqual(len(project.naps), 13, 'it returned at the first look after the file appeared')

    def test_a_recorded_process_counts_only_while_it_is_still_that_program(self):
        project = Project(self)
        running = {'4321': 'caffeinate -is python3 scripts/continue_archive.py --batch 50', '77': 'python3 scripts/batch_import.py --worker 3'}

        def ps(command, **kwargs):
            self.assertEqual(command[:2] + command[3:], ['ps', '-p', '-o', 'command='])
            return type('Done', (), {'stdout': running.get(command[2], '')})()
        pidfile = project.capture/'supervisor-pid.txt'
        with patch.object(continue_archive.subprocess, 'run', ps):
            self.assertIsNone(continue_archive.alive(pidfile, 'continue_archive.py'), 'no pid was recorded')
            pidfile.write_text('4321\n')
            self.assertEqual(continue_archive.alive(pidfile, 'continue_archive.py'), 4321)
            self.assertIsNone(continue_archive.alive(pidfile, 'continue_archive.py', exclude=(4321,)), 'this process itself does not count')
            self.assertIsNone(continue_archive.alive(pidfile, 'batch_import.py'), 'the pid now belongs to another program')
            pidfile.write_text('77\n')
            self.assertIsNone(continue_archive.alive(pidfile, 'batch_import.py'), 'a worker is not the collector')
            pidfile.write_text('not a number')
            self.assertIsNone(continue_archive.alive(pidfile, 'batch_import.py'))

    def test_a_command_must_succeed_and_its_output_is_read_without_the_line_break(self):
        Project(self)
        asked = []

        def process(command, **options):
            asked.append((command, options['check']))
            return type('Done', (), {'stdout': 'abc1234\n'})()
        with patch.object(continue_archive.subprocess, 'run', process):
            self.assertEqual(continue_archive.run('git', 'rev-parse', 'HEAD', output=True), 'abc1234')
            self.assertIsNone(continue_archive.run('git', 'fetch', 'origin', 'develop'))
        self.assertEqual(asked, [(['git', 'rev-parse', 'HEAD'], True), (['git', 'fetch', 'origin', 'develop'], True)],
                         'check=True: a command that fails raises instead of being read as an empty answer')


class SuperviseTests(unittest.TestCase):
    """The loop between batches: when it collects, stages, retries and stops. The collector is a stand-in."""

    def setUp(self):
        self.project = Project(self)
        self.project.write('capture/last-deploy.json', {'checked': 3})
        self.staged, self.collected, self.runs = [], [], []
        publish = patch.object(continue_archive, 'publish', lambda batch: self.staged.append(self.project.read('capture/batch-state.json')['coverage']['attempted']))
        publish.start()
        self.addCleanup(publish.stop)

    def collector(self, *outcomes):
        """Each outcome is (exit status, what the collector printed, its state afterwards, competitions attempted afterwards)."""
        outcomes, project, test = iter(outcomes), self.project, self

        class Collector:
            pid = 5150

            def __init__(self, command, stdout, stderr):
                test.collected.append(command)
                self.code, said, state, attempted = next(outcomes)
                stdout.write(said)
                events = command[command.index('--limit')+2:][1::2]
                done = project.read('capture/batch-imports/provenance.json')['coverage']['batch']['processed_order']
                waiting = [(item['event'], item['season']) for item in project.read('data/import-plan.json')['queue']]
                if state == 'batch_finished':
                    project.queue(waiting, done+events)
                project.collector_state(state, attempted)

            def wait(self):
                return self.code
        return patch.object(continue_archive.subprocess, 'Popen', Collector)

    def supervise(self, **options):
        return continue_archive.supervise(argparse.Namespace(**{'batch': 2, 'retry_wait': 20, 'max_retries': 1, **options}))

    def test_a_stop_file_ends_the_run_before_anything_is_read_or_started(self):
        (self.project.capture/'stop-all-imports').touch()
        self.supervise()
        self.assertEqual(self.project.phases(), ['stopped_by_request'])

    def test_a_collector_that_stopped_on_an_error_needs_review(self):
        self.project.collector_state('stopped_on_error', 3)
        with self.assertRaisesRegex(RuntimeError, 'Collector needs review: stopped_on_error'):
            self.supervise()

    def test_a_pause_file_stops_at_the_batch_boundary_without_staging(self):
        self.project.collector_state('batch_finished', 5)
        (self.project.capture/'pause-import').touch()
        self.supervise()
        self.assertEqual((self.project.phases(), self.staged), (['stopped_at_boundary'], []))

    def test_batches_are_collected_and_each_finished_one_is_staged_until_the_queue_is_empty(self):
        self.project.collector_state('batch_finished', 3)
        self.project.queue([('e4', '2025-26'), ('e5', '2024-25'), ('e6', '2025-26')], done=['e1', 'e2', 'e3'])
        with self.collector((0, 'ok', 'batch_finished', 5), (0, 'ok', 'batch_finished', 6)):
            self.supervise()
        self.assertEqual([command[1:] for command in self.collected],
                         [['scripts/batch_import.py', '--limit', '2', '--priority', 'e5', '--priority', 'e4'],
                          ['scripts/batch_import.py', '--limit', '1', '--priority', 'e6']])
        self.assertEqual(self.staged, [5, 6], 'nothing new was checked before the first batch, so nothing was staged before it')
        self.assertEqual(self.project.phases(), ['collecting', 'collecting', 'available_queue_exhausted'])
        self.assertEqual((self.project.capture/'collector-pid.txt').read_text(), '5150\n')

    def test_a_source_outage_is_waited_out_and_nothing_is_staged_until_a_batch_finishes_cleanly(self):
        self.project.collector_state('batch_finished', 5)  # two more than the last staged batch
        self.project.queue([('e6', '2025-26'), ('e7', '2025-26')], done=['e1', 'e2', 'e3', 'e4', 'e5'])
        outage = (1, 'urllib.error.HTTPError: HTTP Error 521: <none>\n', 'stopped_on_error', 5)
        with self.collector(outage, (0, 'ok', 'batch_finished', 7)):
            self.supervise()
        self.assertEqual(self.project.phases(), ['collecting', 'waiting_after_source_failure', 'collecting', 'available_queue_exhausted'])
        self.assertEqual(self.staged, [5, 7], 'staged before the outage and after the clean batch, never in between')
        self.assertEqual(sum(self.project.naps), 20*60)

    def test_an_outage_that_outlasts_the_retries_stops_with_the_checkpoints_kept(self):
        self.project.collector_state('batch_finished', 3)
        self.project.queue([('e4', '2025-26')], done=['e1', 'e2', 'e3'])
        outage = (1, 'TimeoutError: The read operation timed out\n', 'stopped_on_error', 3)
        with self.collector(outage, outage), self.assertRaisesRegex(RuntimeError, 'Source unavailable after 2 consecutive retries; checkpoints preserved'):
            self.supervise()
        self.assertEqual(len(self.collected), 2)

    def test_an_outage_after_progress_starts_the_retry_count_again(self):
        self.project.collector_state('batch_finished', 3)
        self.project.queue([('e4', '2025-26'), ('e5', '2025-26'), ('e6', '2025-26')], done=['e1', 'e2', 'e3'])
        stalled = (1, 'ttscore.SourceAccessError: Network retrieval failed: /rounds_schedule2.php\n', 'stopped_on_error', 3)
        advanced = (1, 'ttscore.SourceAccessError: Network retrieval failed: /rounds_schedule2.php\n', 'stopped_on_error', 4)
        with self.collector(stalled, advanced, (0, 'ok', 'batch_finished', 6), (0, 'ok', 'batch_finished', 6)):
            self.supervise(max_retries=1)
        waits = [json.loads(line) for line in self.project.printed.getvalue().splitlines() if 'waiting_after_source_failure' in line]
        self.assertEqual([(wait['attempt'], wait['checked']) for wait in waits], [(1, 3), (1, 4)])

    def test_a_failure_that_is_not_an_outage_stops_for_review(self):
        self.project.collector_state('batch_finished', 3)
        self.project.queue([('e4', '2025-26')], done=['e1', 'e2', 'e3'])
        (self.project.capture/'batch-progress.log').write_text('urllib.error.HTTPError: HTTP Error 521: an outage in an earlier batch\n')
        broken = (1, 'import_csv.DataError: Fixture ttscore-game-270056: identical clubs\n', 'stopped_on_error', 3)
        with self.collector(broken), self.assertRaisesRegex(RuntimeError, 'Collector failed; checkpoints preserved'):
            self.supervise()

    def test_a_pause_during_the_wait_stops_at_the_boundary(self):
        self.project.collector_state('batch_finished', 3)
        self.project.queue([('e4', '2025-26')], done=['e1', 'e2', 'e3'])
        self.project.on_nap = lambda: (self.project.capture/'pause-import').touch()
        with self.collector((1, 'RemoteDisconnected: Remote end closed connection without response\n', 'stopped_on_error', 3)):
            self.supervise()
        self.assertEqual(self.project.phases()[-2:], ['waiting_after_source_failure', 'stopped_at_boundary'])
        self.assertEqual(len(self.collected), 1)

    def test_a_collector_that_is_already_running_is_waited_for_not_doubled(self):
        self.project.collector_state('batch_finished', 3)
        self.project.queue([], done=['e1', 'e2', 'e3'])
        seen = iter([None, 5150, 5150, None])  # the supervisor's own record, then the collector until it ends
        with patch.object(continue_archive, 'alive', lambda *args, **kwargs: next(seen)):
            self.supervise()
        self.assertEqual(self.project.phases(), ['waiting_for_current_batch', 'available_queue_exhausted'])
        self.assertEqual((self.project.naps, self.collected), ([5], []))


class PublishTests(unittest.TestCase):
    """Staging a batch: every command is a stand-in, so nothing is committed, pushed or asked of GitHub."""

    RELEASE = {'checked': 7, 'pending': 2, 'counts': {'matches': 120, 'doubles': 9, 'fixtures': 14}}

    def setUp(self):
        self.project = Project(self)
        for name in ('index.html', 'coverage.json', 'provenance.json', 'README.md', 'imports/matches.csv', 'dist/index.html'):
            self.project.write(name, {'built': name})
        self.changed = ['imports/matches.csv', 'README.md']
        self.pushes = iter([None])            # None: the push goes through; an exception: it is refused
        self.validation = iter([[{'name': 'Validate archive', 'status': 'completed', 'conclusion': 'success'}]])
        self.calls = []
        for stand_in in (patch.object(continue_archive, 'run', self.command), patch.object(continue_archive.subprocess, 'run', self.audit),
                         patch.object(continue_archive, 'build_site', lambda: None)):
            stand_in.start()
            self.addCleanup(stand_in.stop)

    def audit(self, command, stdout, stderr, check):
        self.assertEqual(command[1:], ['scripts/release_batch.py', '--baseline', 'capture/batch-baseline', '--allow-pending', '--promote'])
        stdout.write(json.dumps(self.RELEASE))

    def command(self, *command, output=False):
        self.calls.append(command)
        if command[0] == 'git':
            answers = {('remote', 'get-url'): continue_archive.REMOTE, ('rev-parse', 'HEAD'): 'abc1234', ('rev-parse', 'origin/develop'): 'abc1234',
                       ('diff', '--name-only'): '\n'.join(self.changed)}
            if command[1] == 'push':
                refusal = next(self.pushes)
                if refusal:
                    raise refusal
            if command[1] not in ('remote', 'fetch', 'rev-parse', 'status', 'diff', 'add', 'commit', 'push'):
                raise AssertionError(f'unexpected command: {command}')
            return answers.get(command[1:3], '')
        if command[0] == 'gh':
            answer = next(self.validation)
            if isinstance(answer, Exception):
                raise answer
            return json.dumps(answer)
        if command[0] == 'node' or command[1] in ('scripts/import_csv.py', 'scripts/build.py', '-m'):
            return ''
        raise AssertionError(f'unexpected command: {command}')  # fail closed

    def git(self, verb):
        return [command[2:] for command in self.calls if command[:2] == ('git', verb)]

    def test_a_validated_batch_is_committed_pushed_to_develop_and_recorded_once_github_passes_it(self):
        continue_archive.publish(50)
        self.assertEqual(self.git('add'), [('--', 'README.md', 'imports/matches.csv')], 'only the paths a batch may change')
        self.assertEqual(self.git('commit'), [('-m', 'Expand archive to 120 singles across 7 checked competitions')])
        self.assertEqual(self.git('push'), [('origin', 'HEAD:develop')])
        self.assertEqual(self.project.phases(), ['auditing_release', 'waiting_for_validation', 'staged'])
        record = self.project.read('capture/last-deploy.json')
        self.assertRegex(record.pop('staged_at'), r'^\d{4}-\d\d-\d\dT')
        self.assertEqual(record, {'commit': 'abc1234', 'checked': 7, 'eligible': 9, 'singles': 120, 'doubles': 9, 'fixtures': 14,
                                  'next_update_competitions': 50})

    def test_a_batch_that_changed_any_other_path_is_not_committed(self):
        for changed in (['imports/matches.csv', 'src/app.js'], []):
            self.changed, self.calls = changed, []
            with self.assertRaisesRegex(RuntimeError, 'Unexpected release paths'):
                continue_archive.publish(50)
            self.assertEqual((self.git('commit'), self.git('push')), ([], []))

    def test_a_build_that_differs_when_repeated_is_not_committed(self):
        def rebuild():
            (self.project.root/'index.html').write_text('built differently')
        with patch.object(continue_archive, 'build_site', rebuild), self.assertRaisesRegex(RuntimeError, 'Build is not deterministic'):
            continue_archive.publish(50)
        self.assertEqual(self.git('commit'), [])

    def test_a_data_file_too_large_for_the_repository_is_held_for_review(self):
        with (self.project.root/'imports'/'matches.csv').open('wb') as big:
            big.truncate(80_000_000)  # sparse: only its size is looked at
        with self.assertRaisesRegex(RuntimeError, 'Tracked generated data needs size review: imports/matches.csv'):
            continue_archive.publish(50)
        self.assertEqual(self.git('commit'), [])

    def test_a_refused_push_is_tried_again_after_three_minutes(self):
        self.pushes = iter([subprocess.CalledProcessError(1, 'git push'), None])
        continue_archive.publish(50)
        self.assertEqual((len(self.git('push')), self.project.naps), (2, [180]))

    def test_a_failed_validation_stops_before_the_batch_is_recorded_as_staged(self):
        pending = [{'name': 'Validate archive', 'status': 'in_progress', 'conclusion': ''}]
        failed = [{'name': 'Validate archive', 'status': 'completed', 'conclusion': 'failure'}]
        self.validation = iter([subprocess.CalledProcessError(1, 'gh'), pending, failed])
        with self.assertRaisesRegex(RuntimeError, 'GitHub validation failed'):
            continue_archive.publish(50)
        self.assertEqual(self.project.naps, [20, 20])
        self.assertFalse((self.project.capture/'last-deploy.json').exists())

    def test_validation_that_never_finishes_times_out_after_half_an_hour(self):
        self.validation = iter(lambda: [{'name': 'Some other workflow', 'status': 'completed', 'conclusion': 'success'}], None)
        with self.assertRaisesRegex(RuntimeError, 'Timed out waiting for GitHub validation'):
            continue_archive.publish(50)
        self.assertEqual(sum(self.project.naps), 1800)


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.project = Project(self)

    def main(self, *arguments, running=None):
        with patch.object(sys, 'argv', ['continue_archive.py', *arguments]), patch.object(continue_archive, 'alive', lambda *a, **k: running):
            return continue_archive.main()

    def test_only_one_supervisor_runs_at_a_time(self):
        with self.assertRaises(SystemExit) as refused:
            self.main(running=4321)
        self.assertEqual(str(refused.exception), 'Another supervisor is running (pid 4321); stop it before starting a new one')

    def test_settings_that_make_no_sense_are_refused(self):
        for arguments in (['--batch', '0'], ['--retry-wait', '-1'], ['--max-retries', '-1']):
            with patch.object(sys, 'stderr', io.StringIO()) as said, self.assertRaises(SystemExit) as refused:
                self.main(*arguments)
            self.assertEqual(refused.exception.code, 2)
            self.assertIn('Batch must be positive; retry settings non-negative', said.getvalue())

    def test_detached_it_starts_itself_in_the_background_and_records_the_process(self):
        started = []

        class Background:
            pid = 6200

            def __init__(self, command, **options):
                started.append((command, options))
        with patch.object(continue_archive.subprocess, 'Popen', Background):
            self.main('--detach', '--batch', '25')
        (command, options), = started
        self.assertEqual(command[:2] + command[4:], ['caffeinate', '-is', '--batch', '25', '--retry-wait', '20', '--max-retries', '6'])
        self.assertEqual((Path(command[3]).name, options['start_new_session'], options['cwd']), ('continue_archive.py', True, self.project.root))
        self.assertEqual((self.project.capture/'supervisor-pid.txt').read_text(), '6200\n')
        self.assertIn('Supervisor started in the background (pid 6200)', self.project.printed.getvalue())

    def test_a_run_that_fails_records_why_before_it_ends(self):
        self.project.collector_state('needs_attention', 3)
        with self.assertRaisesRegex(RuntimeError, 'Collector needs review: needs_attention'):
            self.main()
        self.assertEqual(self.project.read('capture/supervisor-state.json')['reason'], 'Collector needs review: needs_attention')
        self.assertEqual(self.project.phases(), ['needs_review'])
        self.assertIn(('chdir', self.project.root), self.project.commands)


if __name__ == '__main__':
    unittest.main()
