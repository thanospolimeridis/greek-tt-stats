"""The watch on GitHub: when it opens an issue for the owner and when it closes it (no network; gh is replaced)."""
import datetime as dt
import io
import json
import os
from pathlib import Path
import contextlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import update_watch  # noqa: E402

NOW = dt.datetime(2026, 12, 22, 10, 17, tzinfo=dt.timezone.utc)


def status(state, at='2026-12-21T08:10:00+02:00', last_ok='2026-12-21T08:10:00+02:00'):
    return json.dumps({'at': at, 'status': state, 'last_ok': last_ok})


class VerdictTests(unittest.TestCase):
    def test_a_run_that_finished_needs_nobody(self):
        for state in ('published', 'nothing_new', 'staged'):
            needed, why = update_watch.verdict(status(state), NOW)
            self.assertFalse(needed, state)
            self.assertEqual(why, f"The last run ended 2026-12-21T08:10:00+02:00 as '{state}'.")

    def test_a_run_that_stopped_for_a_person_opens_an_issue(self):
        self.assertEqual(update_watch.verdict(status('stopped'), NOW),
                         (True, 'The last scheduled run, which ended 2026-12-21T08:10:00+02:00, stopped for a person to look.'))

    def test_a_run_that_failed_or_could_not_run_opens_an_issue_whenever_the_mac_shows_its_dialog(self):
        self.assertTrue(update_watch.verdict(status('failed'), NOW)[0])
        self.assertTrue(update_watch.verdict(status('not_run'), NOW)[0], 'not tried again by itself: the Mac shows a dialog')
        retried = json.dumps({'at': '2026-12-22T07:30:00+02:00', 'status': 'not_run', 'retry': True, 'last_ok': '2026-12-21T08:10:00+02:00'})
        self.assertFalse(update_watch.verdict(retried, NOW)[0], 'the next daily start tries again: only a notification on the Mac')

    def test_no_finished_run_for_more_than_nine_days_opens_an_issue_like_the_watchdog_on_the_mac(self):
        eight = json.dumps({'at': '2026-12-22T07:30:00+02:00', 'status': 'not_run', 'retry': True, 'last_ok': '2026-12-14T09:04:32+02:00'})
        self.assertFalse(update_watch.verdict(eight, NOW)[0], 'a run that could not run is told on the Mac first; nine days are allowed')
        ten = status('paused', at='2026-12-22T07:30:00+02:00', last_ok='2026-12-12T09:04:32+02:00')
        needed, why = update_watch.verdict(ten, NOW)
        self.assertTrue(needed)
        self.assertIn("since 2026-12-12T09:04:32+02:00; the last one GitHub heard of ended 2026-12-22T07:30:00+02:00 as 'paused'", why)
        needed, why = update_watch.verdict(status('published', last_ok=''), NOW)
        self.assertTrue(needed)
        self.assertIn('as far as GitHub knows', why)

    def test_nothing_heard_or_nothing_readable_opens_an_issue(self):
        for unread in ('', 'not json', '[1, 2]'):
            needed, why = update_watch.verdict(unread, NOW)
            self.assertTrue(needed, unread)
            self.assertIn('GitHub has never heard from the weekly update', why)

    def test_the_issue_mentions_the_owner_and_says_where_the_reason_is_without_any_detail_from_the_mac(self):
        text = update_watch.body('The last scheduled run stopped.', 'someone')
        self.assertTrue(text.startswith('@someone The last scheduled run stopped.'))
        self.assertIn('python3 scripts/schedule_update.py status', text)
        self.assertIn(update_watch.RUNBOOK, text)


class IssueTests(unittest.TestCase):
    """main() with gh answered from a script: one issue at most, closed when all is well again."""

    def watch(self, state, issues=(), *arguments):
        asked = []

        def run(command, **kwargs):
            asked.append(command[1:3])
            if command[1:3] == ['issue', 'list']:
                listed = [{'number': n, 'title': update_watch.TITLE} for n in issues] + [{'number': 99, 'title': 'Another issue'}]
                return type('Done', (), {'stdout': json.dumps(listed)})()
            if command[1:3] in (['issue', 'create'], ['issue', 'close']):
                return type('Done', (), {'stdout': ''})()
            raise AssertionError(f'unexpected command: {command}')  # fail closed
        with patch.object(update_watch.subprocess, 'run', run), patch.dict(os.environ, {'STATUS': state, 'OWNER': 'someone'}), \
                patch.object(update_watch.dt, 'datetime', type('Clock', (dt.datetime,), {'now': classmethod(lambda cls, tz=None: NOW)})), \
                patch.object(sys, 'argv', ['update_watch.py', *arguments]), contextlib.redirect_stdout(io.StringIO()) as said:
            update_watch.main()
        return asked, said.getvalue()

    def test_an_issue_is_opened_once(self):
        self.assertEqual(self.watch(status('stopped'))[0], [['issue', 'list'], ['issue', 'create']])
        self.assertEqual(self.watch(status('stopped'), issues=[7])[0], [['issue', 'list']], 'one open already: nothing more')

    def test_the_issue_is_closed_once_a_run_has_finished(self):
        self.assertEqual(self.watch(status('published'), issues=[7])[0], [['issue', 'list'], ['issue', 'close']])
        self.assertEqual(self.watch(status('published'))[0], [['issue', 'list']], 'another issue is never touched')

    def test_a_dry_run_changes_nothing(self):
        asked, said = self.watch(status('stopped'), (), '--dry-run')
        self.assertEqual((asked, said.splitlines()[-1]), ([], 'Would open an issue.'))


if __name__ == '__main__':
    unittest.main()
