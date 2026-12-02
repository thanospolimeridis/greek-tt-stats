"""The one-command update: when it refreshes, when it publishes and when it stops (no network, no real Git)."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import import_rankings  # noqa: E402
import update_site  # noqa: E402
from import_csv import DataError  # noqa: E402
from update_site import Stop  # noqa: E402
import test_import_rankings as source  # noqa: E402


def options(**given):
    return argparse.Namespace(**{'publish': False, 'deep': False, 'as_of': '2026-11-29', **given})


class RunTests(unittest.TestCase):
    """update() with the refresh, Git and the release replaced by recorders."""

    def run_update(self, args, *, result, branch='develop', waiting='0', unfinished=None, checked='2026-11-22', revised=()):
        calls, cycles = [], []

        def git(*command):
            calls.append(command)
            return {('branch', '--show-current'): branch, ('rev-list', '--count', 'origin/main..origin/develop'): waiting}.get(command, '')

        def cycle(namespace):
            cycles.append(namespace)
            if isinstance(result, Exception):
                raise result
            return result

        published = []
        with patch.object(update_site.refresh, 'git', git), patch.object(update_site.refresh, 'run', cycle), \
                patch.object(update_site.refresh, 'say', lambda text: None), patch.object(update_site, 'unfinished', lambda cycles: unfinished), \
                patch.object(update_site, 'checked_through', lambda: checked), patch.object(update_site, 'revised_rankings', lambda cache: list(revised)), \
                patch.object(update_site, 'publish', lambda: published.append(True) or '1.5.1'):
            try:
                summary = update_site.update(args)
            except Stop as stop:
                summary = stop
        return summary, cycles, published, calls

    STAGED = {'result': 'staged', 'commit': 'abc1234', 'requests': 150, 'news': ['12 new singles']}
    QUIET = {'result': 'nothing_new', 'requests': 101}

    def test_nothing_new_ends_the_run_without_a_release(self):
        summary, cycles, published, calls = self.run_update(options(publish=True), result=self.QUIET)
        self.assertEqual((summary['status'], summary['requests'], published), ('nothing_new', 101, []))
        self.assertEqual((cycles[0].as_of, cycles[0].recheck_sheets, cycles[0].always, cycles[0].no_stage), ('2026-11-29', False, False, False))
        self.assertIn(('merge', '--ff-only', 'origin/develop'), calls)  # the develop checkout is brought up to date first

    def test_a_refresh_is_staged_and_published_only_when_asked(self):
        summary, _, published, _ = self.run_update(options(), result=self.STAGED)
        self.assertEqual((summary['status'], summary['commit'], published), ('staged', 'abc1234', []))
        summary, _, published, _ = self.run_update(options(publish=True), result=self.STAGED)
        self.assertEqual((summary['status'], summary['version'], published), ('published', '1.5.1', [True]))

    def test_a_refresh_never_carries_other_unreleased_work_to_the_public_site(self):
        summary, _, published, _ = self.run_update(options(publish=True), result=self.STAGED, waiting='2')
        self.assertEqual((summary['status'], published), ('staged', []))

    def test_publishing_needs_the_develop_checkout_and_says_so_before_any_request(self):
        stop, cycles, published, _ = self.run_update(options(publish=True), result=self.STAGED, branch='claude/data-refresh')
        self.assertEqual((stop.code, cycles, published), (3, [], []))
        summary, cycles, _, calls = self.run_update(options(), result=self.STAGED, branch='claude/data-refresh')
        self.assertEqual((summary['status'], len(cycles)), ('staged', 1))  # staging alone works from any checkout at origin/develop
        self.assertNotIn(('merge', '--ff-only', 'origin/develop'), calls)

    def test_newer_scripts_pulled_into_the_checkout_restart_the_run_once(self):
        heads = iter(['aaa', 'bbb', 'bbb', 'bbb'])

        def git(*command):
            if command == ('rev-parse', 'HEAD'):
                return next(heads)
            return {('branch', '--show-current'): 'develop', ('rev-list', '--count', 'origin/main..origin/develop'): '0'}.get(command, '')
        ran = []
        with patch.object(update_site.refresh, 'git', git), patch.object(update_site.refresh, 'run', lambda ns: ran.append(ns) or self.QUIET), \
                patch.object(update_site.refresh, 'say', lambda text: None), patch.object(update_site, 'unfinished', lambda cycles: None), \
                patch.object(update_site, 'checked_through', lambda: '2026-11-22'), patch.dict(os.environ, {}, clear=False):
            os.environ.pop(update_site.RESTARTED, None)
            with self.assertRaises(update_site.Restart):  # the merge moved HEAD from aaa to bbb
                update_site.update(options())
            self.assertEqual(ran, [])  # nothing was started with the scripts as they were
            os.environ[update_site.RESTARTED] = '1'
            self.assertEqual(update_site.update(options())['status'], 'nothing_new')  # the restarted run goes on

    def test_an_interrupted_cycle_is_finished_before_a_new_one(self):
        _, cycles, _, _ = self.run_update(options(), result=self.STAGED, unfinished='2026-11-27')
        self.assertEqual(cycles[0].as_of, '2026-11-27')

    def test_a_cutoff_already_checked_makes_no_request(self):
        summary, cycles, _, _ = self.run_update(options(as_of='2026-11-22'), result=self.STAGED)
        self.assertEqual((summary['status'], cycles), ('nothing_new', []))

    def test_a_stop_in_the_refresh_is_a_stop_for_review(self):
        stop, _, published, _ = self.run_update(options(publish=True), result=DataError('Event 874: 1 published record(s) changed'))
        self.assertEqual((stop.code, published), (2, []))
        self.assertIn('Event 874', str(stop))

    def test_the_deep_pass_reads_every_sheet_and_reports_revised_rankings_after_publishing(self):
        summary, cycles, _, _ = self.run_update(options(deep=True), result=self.QUIET)
        self.assertEqual((summary['status'], cycles[0].recheck_sheets), ('nothing_new', True))
        stop, _, published, _ = self.run_update(options(deep=True, publish=True), result=self.STAGED, revised=['Men 2026-10-30 (--replace 15:2026-10-30)'])
        self.assertEqual((stop.code, stop.summary['status'], stop.summary['revised_rankings'], published),
                         (2, 'published', ['Men 2026-10-30 (--replace 15:2026-10-30)'], [True]))


class HelperTests(unittest.TestCase):
    def test_only_one_run_at_a_time_and_a_dead_lock_is_taken_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp)/'capture'/'update.lock'
            with update_site.single_run(lock):
                self.assertEqual(lock.read_text(), str(os.getpid()))
                with self.assertRaisesRegex(Stop, 'Another update is running'):
                    with update_site.single_run(lock):
                        pass
            self.assertFalse(lock.exists())
            lock.write_text('999999999')  # no such process
            with update_site.single_run(lock):
                self.assertEqual(lock.read_text(), str(os.getpid()))

    def test_unfinished_names_the_cycle_that_was_never_staged(self):
        with tempfile.TemporaryDirectory() as tmp:
            cycles = Path(tmp)
            for name, note in (('2026-11-22', {'staged': 'abc'}), ('2026-11-29', {'as_of': '2026-11-29'}), ('2026-11-30', None)):
                (cycles/name).mkdir()
                if note:
                    (cycles/name/'cycle.json').write_text(json.dumps(note))
            (cycles/'checks.log').write_text('{}\n')
            self.assertEqual(update_site.unfinished(cycles), '2026-11-29')
            (cycles/'2026-11-29'/'cycle.json').write_text(json.dumps({'staged': 'def'}))
            self.assertIsNone(update_site.unfinished(cycles))

    def test_every_outcome_has_a_plain_sentence(self):
        say = update_site.describe
        self.assertEqual(say({'status': 'published', 'version': '1.5.2', 'news': ['12 new singles', '3 new team fixtures']}),
                         'Published as v1.5.2: 12 new singles; 3 new team fixtures.')
        self.assertEqual(say({'status': 'nothing_new', 'requests': 102}), 'Nothing new at the source. Nothing was changed.')
        self.assertIn('staged but not published (12 new singles)', say({'status': 'staged', 'news': ['12 new singles']}))
        self.assertEqual(say({'status': 'stopped', 'reason': 'Event 874 changed'}), 'Stopped for review: Event 874 changed')
        self.assertEqual(say({'status': 'stopped', 'done': 'published', 'version': '1.5.2', 'reason': 'a ranking list was revised'}),
                         'Stopped for review (v1.5.2 was published first): a ranking list was revised')
        self.assertEqual(say({'status': 'not_run', 'reason': 'Another update is running'}), 'Could not run: Another update is running')
        self.assertEqual(say({'status': 'failed', 'reason': 'OSError: disk full'}), 'Failed part-way: OSError: disk full')

    def test_each_run_is_added_to_the_run_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'capture'/'update-runs.log'
            update_site.log_run({'status': 'nothing_new'}, log, now='2026-12-07T07:31:00+02:00')
            update_site.log_run({'status': 'published', 'version': '1.5.2', 'news': ['Πάτρα']}, log, now='2026-12-14T07:40:00+02:00')
            lines = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(lines, [{'at': '2026-12-07T07:31:00+02:00', 'status': 'nothing_new'},
                                 {'at': '2026-12-14T07:40:00+02:00', 'status': 'published', 'version': '1.5.2', 'news': ['Πάτρα']}])

    def test_the_notification_quotes_its_text_and_never_fails_the_run(self):
        calls = []
        done = type('Done', (), {'returncode': 0})()
        with patch.object(update_site.sys, 'platform', 'darwin'), patch.object(update_site.subprocess, 'run', lambda *a, **k: calls.append(a[0]) or done):
            self.assertTrue(update_site.notify('Stopped: the "2010" club \\ again'))
        self.assertEqual(calls, [['osascript', '-e', 'display notification "Stopped: the \\"2010\\" club \\\\ again" with title "Greek TT Archive"']])
        def missing(*a, **k):
            raise FileNotFoundError('osascript')
        with patch.object(update_site.sys, 'platform', 'darwin'), patch.object(update_site.subprocess, 'run', missing):
            self.assertFalse(update_site.notify('x'))
        with patch.object(update_site.sys, 'platform', 'linux'), patch.object(update_site.subprocess, 'run', missing):
            self.assertFalse(update_site.notify('x'))

    def test_a_ranking_list_the_source_revised_is_named_and_an_excepted_club_is_not_a_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'ranking-history'
            source.held(folder)  # the 1 October list, as imported
            exceptions = Path(tmp)/'exceptions.json'
            exceptions.write_text(json.dumps({'version': 1, 'clubs': [{'player_id': 'httf-102', 'source_club': '2010',
                                                                        'reviewed': '2026-11-26', 'evidence': 'a year in the club field'}]}))
            selector = source.SELECTOR.format(latest='2026-10-01', older='')

            def check(latest_rows):
                pages = {source.SELECTOR_KEY: selector, source.LATEST: source.table(latest_rows)}
                with patch.object(update_site.ranking_history, 'FOLDER', folder), patch.object(import_rankings, 'EXCEPTIONS', exceptions), \
                        patch.object(update_site, 'Client', lambda cache, delay: source.FakeSource(pages)):
                    return update_site.revised_rankings(Path(tmp)/'cache')
            self.assertEqual(check(source.OCTOBER), [])
            self.assertEqual(check([(1, '101', 'One', '900.5'), (2, '102', 'Two', '800.0', '2010')]), [])
            self.assertEqual(check([(1, '101', 'One', '900.5'), (2, '103', 'Three', '850.0'), (3, '102', 'Two', '800.0')]),
                             ['Men 2026-10-01 (--replace 15:2026-10-01)'])


if __name__ == '__main__':
    unittest.main()
