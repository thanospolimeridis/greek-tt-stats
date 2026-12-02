"""The weekly background job: what it runs, where and when (nothing is installed by these tests)."""
from pathlib import Path
import plistlib
import sys
import unittest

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


if __name__ == '__main__':
    unittest.main()
