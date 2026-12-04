"""The weekly background job: what it runs, where and when (nothing is installed by these tests)."""
import contextlib
import io
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import schedule_update  # noqa: E402


class JobTests(unittest.TestCase):
    def test_the_job_runs_the_publishing_update_in_the_develop_checkout_on_monday_morning(self):
        job = schedule_update.job('/repo/develop', '/opt/python/bin/python3', '/repo/capture')
        self.assertEqual(job['ProgramArguments'], ['/opt/python/bin/python3', '/repo/develop/scripts/update_site.py', '--publish', '--notify'])
        self.assertEqual(job['WorkingDirectory'], '/repo/develop')
        self.assertEqual(job['StartCalendarInterval'], {'Weekday': 1, 'Hour': 7, 'Minute': 30})
        self.assertEqual(job['StandardOutPath'], '/repo/capture/update-site.log')
        self.assertEqual(job['StandardErrorPath'], job['StandardOutPath'])
        path = job['EnvironmentVariables']['PATH'].split(':')
        self.assertEqual(path[0], '/opt/python/bin')  # this Python first, then where git, gh and node live
        self.assertTrue({'/opt/homebrew/bin', '/usr/bin'} <= set(path))
        self.assertEqual(len(path), len(set(path)))
        self.assertEqual(plistlib.loads(plistlib.dumps(job)), job)  # a valid property list
        self.assertEqual(schedule_update.job('/r', '/p/python3', '/c', weekday=5, hour=18, minute=5)['StartCalendarInterval'],
                         {'Weekday': 5, 'Hour': 18, 'Minute': 5})

    def test_the_develop_checkout_is_found_among_the_worktrees(self):
        listing = ('worktree /repo\nHEAD aaa\nbranch refs/heads/claude/data-refresh\n\n'
                   'worktree /repo/.claude/worktrees/versioning\nHEAD bbb\nbranch refs/heads/develop\n\n'
                   'worktree /repo/.claude/worktrees/demo\nHEAD ccc\ndetached\n')
        self.assertEqual(schedule_update.develop_checkout(listing), Path('/repo/.claude/worktrees/versioning'))
        self.assertIsNone(schedule_update.develop_checkout('worktree /repo\nHEAD aaa\nbranch refs/heads/main\n'))

    def test_install_refuses_a_checkout_whose_script_does_not_know_the_job_options(self):
        from unittest.mock import patch
        answers = {'--help': (0, 'usage: update_site.py [-h] [--publish] [--deep]')}

        def run(command, **kwargs):
            code, out = answers.get(command[-1], (0, ''))
            return type('Done', (), {'returncode': code, 'stdout': out, 'stderr': 'not a fast-forward'})()
        with patch.object(schedule_update.subprocess, 'run', run):
            self.assertIn('does not accept --publish --notify', schedule_update.make_ready('/repo/develop', 'python3'))
            answers['--help'] = (0, 'usage: update_site.py [-h] [--publish] [--deep] [--as-of AS_OF] [--notify]')
            self.assertIsNone(schedule_update.make_ready('/repo/develop', 'python3'))
            answers[f'origin/{schedule_update.BRANCH}'] = (1, '')
            self.assertIn('not a fast-forward', schedule_update.make_ready('/repo/develop', 'python3'))

    def test_the_last_runs_are_read_from_the_run_log(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'update-runs.log'
            self.assertEqual(schedule_update.last_runs(log), [])
            log.write_text(''.join(f'{{"at": "day {i}", "status": "nothing_new"}}\n' for i in range(8)))
            self.assertEqual([r['at'] for r in schedule_update.last_runs(log, 3)], ['day 5', 'day 6', 'day 7'])


    def test_the_job_file_belongs_to_the_user_and_is_named_after_the_job(self):
        self.assertEqual(schedule_update.agent_file(), Path.home()/'Library'/'LaunchAgents'/'io.github.greek-tt-stats.weekly-update.plist')


class CommandTests(unittest.TestCase):
    """The command with launchd, Git and the user's job folder replaced: nothing real is installed, started or removed."""

    WORKTREES = 'worktree /repo\nHEAD aaa\nbranch refs/heads/main\n\nworktree /repo/develop\nHEAD bbb\nbranch refs/heads/develop\n'
    USAGE = 'usage: update_site.py [-h] [--publish] [--deep] [--as-of AS_OF] [--notify]'

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.agent = self.folder/'LaunchAgents'/'job.plist'
        self.capture = self.folder/'capture'
        self.capture.mkdir()
        self.calls = []
        self.answers = {}  # the first words of a command -> (exit status, stdout, stderr); the default is success
        self.worktrees = self.WORKTREES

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
        with patch.object(schedule_update, 'agent_file', lambda: self.agent), patch.object(schedule_update.subprocess, 'run', run), \
                patch.object(schedule_update.refresh, 'CAPTURE', self.capture), patch.object(sys, 'platform', platform), \
                patch.object(sys, 'argv', ['schedule_update.py', *arguments]), contextlib.redirect_stdout(printed):
            schedule_update.main()
        return printed.getvalue()

    def launchd(self):
        return [command[1] for command in self.calls if command[0] == 'launchctl']

    def test_show_prints_the_job_and_installs_nothing(self):
        shown = plistlib.loads(self.run_command('show').encode())
        self.assertEqual(shown, schedule_update.job(Path('/repo/develop'), sys.executable, self.capture))
        self.assertEqual((self.launchd(), self.agent.exists()), ([], False))

    def test_install_replaces_an_earlier_copy_and_says_when_the_job_runs(self):
        said = self.run_command('install', '--weekday', '5', '--hour', '18', '--minute', '5')
        self.assertIn('Installed: every Friday at 18:05, in /repo/develop.', said)
        self.assertEqual(self.launchd(), ['bootout', 'bootstrap'])
        self.assertEqual(self.calls[-1][-1], str(self.agent), 'launchd is given the file that was written')
        written = plistlib.loads(self.agent.read_bytes())
        self.assertEqual(written, schedule_update.job(Path('/repo/develop'), sys.executable, self.capture, 5, 18, 5))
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
        self.assertEqual((self.launchd(), self.agent.exists()), ([], False), 'a refused install leaves nothing behind')

    def test_install_reports_a_job_that_launchd_would_not_load(self):
        self.answers['launchctl', 'bootstrap'] = (5, '', 'Bootstrap failed: 5: Input/output error')
        with self.assertRaisesRegex(SystemExit, 'launchd did not load it: Bootstrap failed: 5'):
            self.run_command('install')

    def test_remove_unloads_the_job_and_deletes_its_file(self):
        self.run_command('install')
        self.assertEqual(self.run_command('remove'), 'Removed.\n')
        self.assertEqual((self.launchd()[-1], self.agent.exists()), ('bootout', False))
        self.assertEqual(self.run_command('remove'), 'It was not installed.\n')

    def test_run_starts_the_installed_job_and_says_where_to_follow_it(self):
        self.assertIn(f"Started. Follow it in {self.capture/'update-site.log'}", self.run_command('run'))
        self.assertEqual(self.launchd(), ['kickstart'])
        self.answers['launchctl', 'kickstart'] = (113, '', '')
        with self.assertRaisesRegex(SystemExit, 'Not started: the job is not installed'):
            self.run_command('run')

    def test_status_tells_an_installed_job_from_one_launchd_has_not_loaded(self):
        self.assertEqual(self.run_command('status'), 'Not installed.\nNo run recorded yet.\n')
        self.run_command('install')
        self.assertIn('Installed: every Monday at 07:30, in /repo/develop.\n', self.run_command('status'))
        self.answers['launchctl', 'print'] = (113, '', 'Could not find service')
        self.assertIn('in /repo/develop, but launchd has not loaded it; run "install" again.', self.run_command('status'))

    def test_status_lists_the_last_runs_with_their_outcome(self):
        (self.capture/'update-runs.log').write_text(
            '{"at": "2026-11-30T07:30", "status": "nothing_new", "as_of": "2026-11-29"}\n'
            '{"at": "2026-12-07T07:30", "status": "published", "as_of": "2026-12-06", "version": "1.5.6", "news": ["12 new singles"]}\n')
        import update_site
        lines = self.run_command('status').splitlines()
        self.assertEqual(lines[1], 'Last runs:')
        self.assertEqual(lines[2:], [f'  {entry["at"]}  {update_site.describe(entry)}' for entry in schedule_update.last_runs(self.capture/'update-runs.log')])
        self.assertIn('1.5.6', lines[3])

    def test_other_systems_are_told_to_use_their_own_scheduler(self):
        with self.assertRaisesRegex(SystemExit, 'This installs a macOS launchd job'):
            self.run_command('install', platform='linux')
        self.assertEqual((self.calls, self.agent.exists()), ([], False))


if __name__ == '__main__':
    unittest.main()
