"""The background jobs: what they run, where and when (nothing is installed by these tests)."""
import contextlib
import io
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import schedule_update  # noqa: E402
import update_site  # noqa: E402


class JobTests(unittest.TestCase):
    def test_the_update_starts_every_day_and_does_its_work_once_a_week(self):
        job = schedule_update.job('/repo/develop', '/opt/python/bin/python3', '/repo/capture')
        self.assertEqual(job['ProgramArguments'], ['/opt/python/bin/python3', '/repo/develop/scripts/update_site.py', '--publish', '--notify', '--weekly', '1'],
                         'Python itself, which macOS has let into the project folder; --weekly makes every start after the week\'s run a no-op')
        self.assertEqual(job['WorkingDirectory'], '/repo/develop')
        self.assertEqual(job['StartCalendarInterval'], {'Hour': 7, 'Minute': 30}, 'no weekday: a run that could not finish is tried again the next day')
        self.assertEqual(job['StandardOutPath'], '/repo/capture/update-site.log')
        self.assertEqual(job['StandardErrorPath'], job['StandardOutPath'])
        self.assertTrue(job['AbandonProcessGroup'], 'the dialog a run opens when a person is needed outlives the run')
        path = job['EnvironmentVariables']['PATH'].split(':')
        self.assertEqual(path[0], '/opt/python/bin')  # this Python first, then where git, gh and node live
        self.assertTrue({'/opt/homebrew/bin', '/usr/bin'} <= set(path))
        self.assertEqual(len(path), len(set(path)))
        self.assertEqual(plistlib.loads(plistlib.dumps(job)), job)  # a valid property list
        friday = schedule_update.job('/r', '/p/python3', '/c', weekday=5, hour=18, minute=5)
        self.assertEqual((friday['StartCalendarInterval'], friday['ProgramArguments'][-1]), ({'Hour': 18, 'Minute': 5}, '5'))
        self.assertEqual(schedule_update.job('/r', '/p/python3', '/c', weekday=0)['ProgramArguments'][-1], '7', 'Sunday, as --weekly counts it')
        # Every option the job passes is one the update script accepts.
        usage = subprocess.run([sys.executable, str(schedule_update.SCRIPTS/'update_site.py'), '--help'], capture_output=True, text=True).stdout
        for option in job['ProgramArguments'][2:5]:
            self.assertIn(option, usage)

    def test_the_watchdog_uses_nothing_of_the_project_and_speaks_up_when_no_update_has_finished_for_too_long(self):
        job = schedule_update.watchdog('/state')
        self.assertEqual((job['ProgramArguments'][:2], job['ProgramArguments'][3:5], job['StartCalendarInterval']),
                         (['/bin/sh', '-c'], ['watchdog', '/state/last-ok'], {'Hour': 12, 'Minute': 0}))
        self.assertEqual(plistlib.loads(plistlib.dumps(job)), job)
        self.assertNotIn('python', job['ProgramArguments'][2].lower(), 'what it runs is a shell line: no Python, no file of the project')
        check = job['ProgramArguments'][2].replace('/usr/bin/osascript -e', '/bin/echo DIALOG')  # the real check, without the dialog
        with tempfile.TemporaryDirectory() as tmp:
            stamp = Path(tmp)/'last-ok'
            speaks = lambda: subprocess.run(['/bin/sh', '-c', check, 'watchdog', str(stamp), 'no update'],  # noqa: E731
                                            capture_output=True, text=True).stdout.startswith('DIALOG')
            self.assertTrue(speaks(), 'no update has ever finished')
            stamp.write_text('now')
            self.assertFalse(speaks())
            for days, expected in ((8, False), (11, True)):
                age = time.time()-days*86400
                os.utime(stamp, (age, age))
                self.assertEqual(speaks(), expected, f'{days} days')

    def test_the_develop_checkout_is_found_among_the_worktrees(self):
        listing = ('worktree /repo\nHEAD aaa\nbranch refs/heads/claude/data-refresh\n\n'
                   'worktree /repo/.claude/worktrees/versioning\nHEAD bbb\nbranch refs/heads/develop\n\n'
                   'worktree /repo/.claude/worktrees/demo\nHEAD ccc\ndetached\n')
        self.assertEqual(schedule_update.develop_checkout(listing), Path('/repo/.claude/worktrees/versioning'))
        self.assertIsNone(schedule_update.develop_checkout('worktree /repo\nHEAD aaa\nbranch refs/heads/main\n'))

    def test_install_refuses_a_checkout_whose_script_does_not_know_the_job_options(self):
        answers = {'--help': (0, 'usage: update_site.py [-h] [--publish] [--deep] [--as-of AS_OF] [--notify]')}

        def run(command, **kwargs):
            code, out = answers.get(command[-1], (0, ''))
            return type('Done', (), {'returncode': code, 'stdout': out, 'stderr': 'not a fast-forward'})()
        with patch.object(schedule_update.subprocess, 'run', run):
            self.assertIn('does not accept --publish --notify --weekly', schedule_update.make_ready('/repo/develop', 'python3'))
            answers['--help'] = (0, 'usage: update_site.py [-h] [--publish] [--deep] [--as-of AS_OF] [--notify] [--weekly WEEKDAY]')
            self.assertIsNone(schedule_update.make_ready('/repo/develop', 'python3'))
            answers[f'origin/{schedule_update.BRANCH}'] = (1, '')
            self.assertIn('not a fast-forward', schedule_update.make_ready('/repo/develop', 'python3'))

    def test_the_last_runs_are_read_from_the_run_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'update-runs.log'
            self.assertEqual(schedule_update.last_runs(log), [])
            log.write_text(''.join(f'{{"at": "day {i}", "status": "nothing_new"}}\n' for i in range(8)))
            self.assertEqual([r['at'] for r in schedule_update.last_runs(log, 3)], ['day 5', 'day 6', 'day 7'])

    def test_a_first_install_gives_the_watchdog_the_time_of_the_last_finished_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, state = Path(tmp)/'update-runs.log', Path(tmp)/'state'
            log.write_text('{"at": "2026-12-02T17:02:46+02:00", "status": "published"}\nnot json\n'
                           '{"at": "2026-12-04T07:30:00+02:00", "status": "not_run"}\n')
            when = schedule_update.seed_heartbeat(log, state)
            self.assertEqual((when.isoformat(), (state/'last-ok').read_text()), ('2026-12-02T17:02:46+02:00', '2026-12-02T17:02:46+02:00\n'),
                             'a run that could not run is no sign of life')
            self.assertEqual(int((state/'last-ok').stat().st_mtime), int(when.timestamp()), 'the watchdog reads the file\'s time')
            self.assertIsNone(schedule_update.seed_heartbeat(log, state), 'an existing heartbeat is never moved')
            fresh = Path(tmp)/'fresh'
            now = schedule_update.dt.datetime(2026, 12, 5, 12, 0, tzinfo=schedule_update.dt.timezone.utc)
            self.assertEqual(schedule_update.seed_heartbeat(Path(tmp)/'no-log', fresh, now=now), now, 'no run yet: the watchdog counts from now')

    def test_the_job_files_belong_to_the_user_and_are_named_after_the_jobs(self):
        agents = Path.home()/'Library'/'LaunchAgents'
        self.assertEqual(schedule_update.agent_file(), agents/'io.github.greek-tt-stats.weekly-update.plist')
        self.assertEqual(schedule_update.agent_file(schedule_update.WATCHDOG), agents/'io.github.greek-tt-stats.update-watchdog.plist')


class CommandTests(unittest.TestCase):
    """The command with launchd, Git and the user's job folder replaced: nothing real is installed, started or removed."""

    WORKTREES = 'worktree /repo\nHEAD aaa\nbranch refs/heads/main\n\nworktree /repo/develop\nHEAD bbb\nbranch refs/heads/develop\n'
    USAGE = 'usage: update_site.py [-h] [--publish] [--deep] [--as-of AS_OF] [--notify] [--weekly WEEKDAY]'

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.agents = self.folder/'LaunchAgents'
        self.capture, self.state = self.folder/'capture', self.folder/'state'
        self.capture.mkdir()
        self.calls = []
        self.answers = {}  # the first words of a command -> (exit status, stdout, stderr); the default is success
        self.worktrees = self.WORKTREES

    def agent(self, label=schedule_update.LABEL):
        return self.agents/f'{label}.plist'

    def run_command(self, *arguments, platform='darwin'):
        def run(command, **kwargs):
            command = [str(part) for part in command]
            self.calls.append(command)
            if command[:3] == ['git', 'worktree', 'list']:
                reply = (0, self.worktrees, '')
            elif command[-1] == '--help' and command[-2].endswith('update_site.py'):
                reply = (0, self.USAGE, '')
            elif command[:2] in (['git', 'fetch'], ['git', 'merge']) or command[0] == 'launchctl':
                reply = (0, '', '')
            else:  # fail closed: anything else would be a real command on this machine
                raise AssertionError(f'unexpected command: {command}')
            reply = self.answers.get(tuple(command[:2]), reply)
            return type('Done', (), dict(zip(('returncode', 'stdout', 'stderr'), reply)))()

        printed = io.StringIO()
        with patch.object(schedule_update, 'agent_file', self.agent), patch.object(schedule_update.subprocess, 'run', run), \
                patch.object(schedule_update.refresh, 'CAPTURE', self.capture), patch.object(sys, 'platform', platform), \
                patch.dict(os.environ, {'GREEK_TT_STATE': str(self.state)}), \
                patch.object(sys, 'argv', ['schedule_update.py', *arguments]), contextlib.redirect_stdout(printed):
            schedule_update.main()
        return printed.getvalue()

    def launchd(self):
        return [command[1] for command in self.calls if command[0] == 'launchctl']

    def test_show_prints_both_jobs_and_installs_nothing(self):
        shown = self.run_command('show')
        first, second = shown.split('<?xml')[1:]
        self.assertEqual(plistlib.loads(('<?xml'+first).encode()), schedule_update.job(Path('/repo/develop'), sys.executable, self.capture))
        self.assertEqual(plistlib.loads(('<?xml'+second).encode()), schedule_update.watchdog(self.state))
        self.assertEqual((self.launchd(), self.agents.exists()), ([], False))

    def test_install_replaces_earlier_copies_and_says_when_the_update_runs(self):
        said = self.run_command('install', '--weekday', '5', '--hour', '18', '--minute', '5')
        self.assertIn('Installed: the update runs on Fridays at 18:05, in /repo/develop, and is tried again on the following days if it could not finish.', said)
        self.assertIn('A watchdog shows a dialog if no update has finished for 9 days.', said)
        self.assertEqual(self.launchd(), ['bootout', 'bootstrap', 'bootout', 'bootstrap'])
        self.assertEqual(plistlib.loads(self.agent().read_bytes()), schedule_update.job(Path('/repo/develop'), sys.executable, self.capture, 5, 18, 5))
        self.assertEqual(plistlib.loads(self.agent(schedule_update.WATCHDOG).read_bytes()), schedule_update.watchdog(self.state))
        self.assertTrue((self.state/'last-ok').exists(), 'the watchdog has a heartbeat to read from the start')
        fetched = [command[:2] for command in self.calls if command[0] == 'git' and command[1] != 'worktree']
        self.assertEqual(fetched, [['git', 'fetch'], ['git', 'merge']], 'the develop checkout is brought up to date first')

    def test_install_needs_a_develop_checkout_that_is_ready(self):
        self.worktrees = 'worktree /repo\nHEAD aaa\nbranch refs/heads/main\n'
        with self.assertRaisesRegex(SystemExit, 'No checkout of develop was found'):
            self.run_command('install')
        self.worktrees = self.WORKTREES
        self.answers['git', 'merge'] = (1, '', 'Not possible to fast-forward')
        with self.assertRaisesRegex(SystemExit, 'Not installed: git merge .* failed in /repo/develop: Not possible to fast-forward'):
            self.run_command('install')
        self.assertEqual((self.launchd(), self.agents.exists()), ([], False), 'a refused install leaves nothing behind')

    def test_install_reports_a_job_that_launchd_would_not_load(self):
        self.answers['launchctl', 'bootstrap'] = (5, '', 'Bootstrap failed: 5: Input/output error')
        with self.assertRaisesRegex(SystemExit, 'launchd did not load it: Bootstrap failed: 5'):
            self.run_command('install')

    def test_remove_unloads_both_jobs_and_deletes_their_files(self):
        self.run_command('install')
        self.assertEqual(self.run_command('remove'), 'Removed.\n')
        self.assertEqual((self.launchd()[-2:], list(self.agents.iterdir())), (['bootout', 'bootout'], []))
        self.assertEqual(self.run_command('remove'), 'It was not installed.\n')

    def test_run_starts_the_installed_update_and_says_where_to_follow_it(self):
        said = self.run_command('run')
        self.assertIn(f"Started. Follow it in {self.capture/'update-site.log'}", said)
        self.assertIn("It does nothing if this week's update has already run.", said)
        self.assertEqual(self.launchd(), ['kickstart'])
        self.answers['launchctl', 'kickstart'] = (113, '', '')
        with self.assertRaisesRegex(SystemExit, 'Not started: the job is not installed'):
            self.run_command('run')

    def test_status_tells_installed_jobs_from_ones_launchd_has_not_loaded(self):
        self.assertEqual(self.run_command('status'), 'The update job is not installed.\nWatchdog: not installed; run "install" to add it.\nNo run recorded yet.\n'
                                                     'Backup: not set up; start it with: python3 scripts/backup_capture.py --to FOLDER\n')
        self.run_command('install')
        said = self.run_command('status')
        self.assertIn('Update job: installed, on Mondays at 07:30, tried again on the following days if it could not finish, in /repo/develop.\n', said)
        self.assertIn('Watchdog: installed.\n', said)
        self.answers['launchctl', 'print'] = (113, '', 'Could not find service')
        said = self.run_command('status')
        self.assertIn('in /repo/develop, but launchd has not loaded it; run "install" again.', said)
        self.assertIn('Watchdog: not installed', said)

    def test_status_says_when_the_job_is_still_the_one_an_older_install_left(self):
        self.agents.mkdir()
        self.agent().write_bytes(plistlib.dumps({'Label': schedule_update.LABEL, 'WorkingDirectory': '/repo/develop',
                                                 'ProgramArguments': ['python3', 'update_site.py', '--publish', '--notify'],
                                                 'StartCalendarInterval': {'Weekday': 1, 'Hour': 7, 'Minute': 30}}))
        self.assertIn('every Monday at 07:30, with no second try (an older install; run install again)', self.run_command('status'))

    def test_status_lists_the_last_runs_with_their_outcome(self):
        (self.capture/'update-runs.log').write_text(
            '{"at": "2026-11-30T07:30", "status": "nothing_new", "as_of": "2026-11-29"}\n'
            '{"at": "2026-12-07T07:30", "status": "published", "as_of": "2026-12-06", "version": "1.5.6", "news": ["12 new singles"]}\n')
        lines = self.run_command('status').splitlines()
        self.assertEqual(lines[2], 'Last runs:')
        self.assertEqual(lines[3:-1], [f'  {entry["at"]}  {update_site.describe(entry)}' for entry in schedule_update.last_runs(self.capture/'update-runs.log')])
        self.assertIn('1.5.6', lines[4])
        self.assertTrue(lines[-1].startswith('Backup: '), 'and where the source pages are backed up')

    def test_pause_and_resume_hold_back_the_scheduled_update_and_status_says_so(self):
        said = self.run_command('pause')
        self.assertIn('Paused: the scheduled update does nothing while', said)
        self.assertTrue((self.capture/update_site.PAUSE).read_text().startswith('Paused by hand on '))
        self.assertIn('PAUSED: Paused by hand on', self.run_command('status'))
        self.assertEqual(self.run_command('resume'), 'Resumed: the next scheduled start runs the update.\n')
        self.assertNotIn('PAUSED', self.run_command('status'))
        self.assertEqual(self.run_command('resume'), 'It was not paused.\n')
        self.assertTrue(set(self.launchd()) <= {'print'}, 'pausing installs, starts and removes nothing')

    def test_other_systems_are_told_to_use_their_own_scheduler(self):
        with self.assertRaisesRegex(SystemExit, 'This installs macOS launchd jobs'):
            self.run_command('install', platform='linux')
        self.assertEqual((self.calls, self.agents.exists()), ([], False))


if __name__ == '__main__':
    unittest.main()
