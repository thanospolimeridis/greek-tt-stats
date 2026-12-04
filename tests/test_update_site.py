"""The one-command update: when it refreshes, when it publishes and when it stops (no network, no real Git)."""
import argparse
import contextlib
import io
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
    REJECTED = [{'category': 'Men', 'date': '2026-12-01', 'reason': 'Malformed ranking row; snapshot rejected'}]
    LEFT_OUT = ('Ranking list(s) rejected and left out of the archive: Men 2026-12-01 (Malformed ranking row; snapshot rejected). '
                'Review them at the source; each is listed with its reason in the ranking history coverage.')
    REVISED = ('The source revised ranking list(s) the archive already holds: Men 2026-10-30 (--replace 15:2026-10-30). '
               'Review them, then take each over with scripts/import_rankings.py --replace.')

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

    def test_a_publish_that_stops_keeps_the_record_of_what_was_staged(self):
        def refused():
            raise Stop(2, 'Release 1.5.2 is cut locally, but the push was refused: hook declined')
        git = lambda *command: {('branch', '--show-current'): 'develop', ('rev-list', '--count', 'origin/main..origin/develop'): '0'}.get(command, '')
        staged = {**self.STAGED, 'rejected_rankings': self.REJECTED}
        with patch.object(update_site.refresh, 'git', git), patch.object(update_site.refresh, 'run', lambda namespace: staged), \
                patch.object(update_site.refresh, 'say', lambda text: None), patch.object(update_site, 'unfinished', lambda cycles: None), \
                patch.object(update_site, 'checked_through', lambda: '2026-11-22'), patch.object(update_site, 'publish', refused):
            with self.assertRaises(Stop) as stopped:
                update_site.update(options(publish=True))
        stop = stopped.exception
        self.assertEqual((stop.code, stop.summary['status'], stop.summary['commit']), (2, 'staged', 'abc1234'))
        self.assertIn('the push was refused', str(stop))
        self.assertEqual(stop.summary['rejected_rankings'], ['Men 2026-12-01 (Malformed ranking row; snapshot rejected)'],
                         'a ranking list rejected in the same run stays in the record')

    def test_the_deep_pass_reads_every_sheet_and_reports_revised_rankings_after_publishing(self):
        summary, cycles, _, _ = self.run_update(options(deep=True), result=self.QUIET)
        self.assertEqual((summary['status'], cycles[0].recheck_sheets), ('nothing_new', True))
        stop, _, published, _ = self.run_update(options(deep=True, publish=True), result=self.STAGED, revised=['Men 2026-10-30 (--replace 15:2026-10-30)'])
        self.assertEqual((stop.code, stop.summary['status'], stop.summary['revised_rankings'], published),
                         (2, 'published', ['Men 2026-10-30 (--replace 15:2026-10-30)'], [True]))
        self.assertEqual(str(stop), self.REVISED)
        self.assertNotIn('rejected_rankings', stop.summary)

    def test_a_rejected_ranking_list_stops_the_run_for_review_once_the_rest_is_published(self):
        staged = {**self.STAGED, 'rejected_rankings': self.REJECTED}
        stop, _, published, _ = self.run_update(options(publish=True), result=staged)
        self.assertEqual((stop.code, str(stop), published), (2, self.LEFT_OUT, [True]), 'the results are published first, then the run stops')
        self.assertEqual((stop.summary['status'], stop.summary['version'], stop.summary['commit'], stop.summary['rejected_rankings']),
                         ('published', '1.5.1', 'abc1234', ['Men 2026-12-01 (Malformed ranking row; snapshot rejected)']))
        # Without a release the refresh is staged as usual, and the run still ends as stopped.
        for args, waiting in ((options(), '0'), (options(publish=True), '2')):
            stop, _, published, _ = self.run_update(args, result=staged, waiting=waiting)
            self.assertEqual((stop.code, str(stop), stop.summary['status'], published), (2, self.LEFT_OUT, 'staged', []))

    def test_a_rejected_ranking_list_stops_a_run_that_had_nothing_else_to_stage(self):
        unchanged = {'result': 'unchanged', 'commit': None, 'requests': 150, 'news': ['official ranking of 2026-12-01'],
                     'rejected_rankings': self.REJECTED}
        stop, _, published, _ = self.run_update(options(publish=True), result=unchanged)
        self.assertEqual((stop.code, str(stop), stop.summary['status'], published), (2, self.LEFT_OUT, 'nothing_new', []))
        # Only a list rejected in this run stops it: the same refresh with every list imported ends cleanly.
        summary, _, _, _ = self.run_update(options(publish=True), result={**unchanged, 'rejected_rankings': []})
        self.assertEqual((summary['status'], 'rejected_rankings' in summary), ('nothing_new', False))

    def test_a_rejected_list_and_a_revised_one_are_reported_in_one_stop(self):
        stop, _, published, _ = self.run_update(options(deep=True, publish=True), result={**self.STAGED, 'rejected_rankings': self.REJECTED},
                                                revised=['Men 2026-10-30 (--replace 15:2026-10-30)'])
        self.assertEqual((stop.code, str(stop), published), (2, self.LEFT_OUT+' '+self.REVISED, [True]))
        self.assertEqual((stop.summary['status'], stop.summary['rejected_rankings'], stop.summary['revised_rankings']),
                         ('published', ['Men 2026-12-01 (Malformed ranking row; snapshot rejected)'], ['Men 2026-10-30 (--replace 15:2026-10-30)']))

    def test_the_stop_names_the_list_the_importer_itself_reported_as_rejected(self):
        """The importer and the ranking step are the real ones, so a renamed field between them cannot pass unnoticed."""
        with tempfile.TemporaryDirectory() as tmp:
            cycle = update_site.refresh.Cycle('2026-11-29', folder=Path(tmp)/'cycle', destination=Path(tmp)/'published')
            source.held(cycle.destination/'ranking-history')  # the 1 October list, imported while it was the latest
            pages = {source.SELECTOR_KEY: source.SELECTOR.format(latest='2026-10-30', older=source.dated('2026-10-01')),
                     source.DATED: source.table(source.OCTOBER),
                     source.LATEST: source.table([(1, '101', 'One', '910.0'), ('x', '102', 'Two', '805.0')])}

            def importer(this, script, *arguments):
                self.assertEqual(Path(script).name, 'import_rankings.py')  # fail closed: the ranking step starts nothing else
                printed = io.StringIO()
                argv = ['import_rankings.py', *(str(part) for part in arguments), '--exceptions', tmp+'/no-exceptions.json']
                with patch.object(sys, 'argv', argv), patch.object(import_rankings, 'build', lambda *a: source.CATALOG), \
                        patch.object(import_rankings, 'Client', lambda *a: source.FakeSource(pages)), contextlib.redirect_stdout(printed):
                    import_rankings.main()
                return printed.getvalue()
            with patch.object(update_site.refresh.Cycle, 'run', importer):
                text, rejected = update_site.refresh.refresh_rankings(cycle)
            held = [c['date'] for c in json.loads((cycle.destination/'ranking-history'/'provenance.json').read_text())['coverage']['rankings']]
        self.assertRegex(text, r'^0 snapshot\(s\) added, 1 earlier one\(s\) moved to their dated request, 1 REJECTED ')
        self.assertEqual(held, ['2026-10-01'], 'the rejected list is left out')
        stop, _, published, _ = self.run_update(options(publish=True), result={**self.STAGED, 'rejected_rankings': rejected})
        self.assertEqual((stop.code, published), (2, [True]))
        self.assertEqual(str(stop), self.LEFT_OUT.replace('2026-12-01', '2026-10-30'))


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
            self.assertEqual(check([(1, '101', 'One', '900.5'), (2, 'pending', 'Two', '800.0')]),
                             ['Men (could not be read: Malformed ranking row; snapshot rejected)'])
            selector = selector.replace('value="15">Men', 'value="16">Women')
            self.assertEqual(check(source.OCTOBER), [], 'a category the source no longer offers is not asked for')

    def test_a_lock_held_by_a_process_of_another_user_counts_as_a_running_update(self):
        def not_ours(pid, signal):
            raise PermissionError(pid)
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp)/'update.lock'
            lock.write_text('4242')
            with patch.object(update_site.os, 'kill', not_ours), self.assertRaisesRegex(Stop, r'Another update is running \(process 4242\)'):
                with update_site.single_run(lock):
                    self.fail('the run must not start')
            self.assertEqual(lock.read_text(), '4242', 'the other run keeps its lock')

    def test_the_archive_records_the_day_it_was_checked_through(self):
        self.assertRegex(update_site.checked_through(), r'^\d{4}-\d\d-\d\d$')


def done(code=0, out='', err=''):
    return type('Done', (), {'returncode': code, 'stdout': out, 'stderr': err})()


class WaitingTests(unittest.TestCase):
    """Waiting for GitHub and for the public site, with both answered from a script and no real pause."""

    def workflow(self, *listings, minutes=30):
        answers, asked, naps = iter(listings), [], []

        def run(command, **kwargs):
            asked.append(command)
            if command[:3] != ['gh', 'run', 'list']:  # fail closed: nothing else may run on this machine
                raise AssertionError(f'unexpected command: {command}')
            listing = next(answers)
            return done(1, '', 'gh: could not connect') if listing is None else done(0, json.dumps(listing))
        with patch.object(update_site.subprocess, 'run', run), patch.object(update_site.time, 'sleep', naps.append):
            return update_site.wait_for_workflow('abc1234def', update_site.DEPLOY, minutes), asked, naps

    def run_of(self, status, conclusion='', name=update_site.DEPLOY):
        return {'name': name, 'status': status, 'conclusion': conclusion}

    def test_it_waits_until_the_named_workflow_has_finished_for_the_commit(self):
        other = self.run_of('completed', 'failure', name='Validate archive')
        result, asked, naps = self.workflow([], None, [other, self.run_of('in_progress')], [other, self.run_of('completed', 'success')])
        self.assertTrue(result, 'another workflow failing does not decide this one')
        self.assertEqual((len(asked), naps), (4, [20, 20, 20]))
        self.assertEqual(asked[0][:5], ['gh', 'run', 'list', '--commit', 'abc1234def'])

    def test_a_failed_run_is_reported_as_failed(self):
        self.assertFalse(self.workflow([self.run_of('completed', 'failure')])[0])
        self.assertFalse(self.workflow([self.run_of('completed', 'success'), self.run_of('completed', 'cancelled')])[0])

    def test_a_workflow_that_never_finishes_stops_the_run_for_review(self):
        with self.assertRaises(Stop) as stopped:
            self.workflow(minutes=0)
        self.assertEqual((stopped.exception.code, str(stopped.exception)),
                         (2, f'Timed out waiting for "{update_site.DEPLOY}" on abc1234'))

    def test_the_public_site_is_asked_for_its_version_until_the_caller_is_satisfied(self):
        replies = iter([OSError('timed out'), b'not json', b'{"version": "1.5.1"}', b'{"version": "1.5.2"}'])
        asked, naps = [], []

        def urlopen(url, timeout):
            asked.append(url)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return contextlib.closing(io.BytesIO(reply))
        with patch.object(update_site.urllib.request, 'urlopen', urlopen), patch.object(update_site.time, 'sleep', naps.append):
            seen = []
            for version in update_site.live_version(attempts=6, pause=15):
                seen.append(version)
                if version == '1.5.2':
                    break
        self.assertEqual(seen, [None, None, '1.5.1', '1.5.2'], 'a site that cannot be read yet is asked again')
        self.assertTrue(all(url.startswith(update_site.SITE+'version.json?t=') for url in asked))
        self.assertEqual(naps, [15, 15, 15])


class PublishTests(unittest.TestCase):
    """publish() with the release script, the push, GitHub and the site replaced: nothing is cut or pushed."""

    def publish(self, *, cut=done(), push=done(), deployed=True, site=('1.5.1', '1.5.2')):
        commands = []

        def run(command, **kwargs):
            commands.append((command, kwargs.get('env', {}).get('PUBLISH')))
            if command[1:] == [str(update_site.SCRIPTS/'release.py'), 'patch']:
                return cut
            if command[:3] == ['git', 'push', '--atomic']:
                return push
            raise AssertionError(f'unexpected command: {command}')  # fail closed
        with patch.object(update_site.subprocess, 'run', run), patch.object(update_site, 'read_version', lambda root: '1.5.2'), \
                patch.object(update_site.refresh, 'git', lambda *command: 'abc1234def'), \
                patch.object(update_site, 'wait_for_workflow', lambda commit, name: deployed), \
                patch.object(update_site, 'live_version', lambda: iter(site)):
            try:
                return update_site.publish(), commands
            except Stop as stop:
                return stop, commands

    def test_a_refresh_is_released_pushed_with_its_tag_and_confirmed_on_the_site(self):
        version, commands = self.publish()
        self.assertEqual(version, '1.5.2')
        self.assertEqual(commands[1], (['git', 'push', '--atomic', 'origin', 'develop', 'develop:main', 'v1.5.2'], '1'),
                         'the guard lets only this push through: develop, main and the tag together, asked for with PUBLISH=1')
        self.assertEqual(len(commands), 2)

    def test_each_step_that_fails_stops_for_review_and_says_how_far_it_got(self):
        stop, commands = self.publish(cut=done(1, '', 'Not released: origin/main has commits this checkout lacks'))
        self.assertEqual((stop.code, len(commands)), (2, 1), 'nothing is pushed when no release was cut')
        self.assertIn('the release was not cut: Not released: origin/main has commits', str(stop))
        stop, _ = self.publish(push=done(1, '', 'Push to main refused by the pre-push guard'))
        self.assertEqual((stop.code, str(stop)), (2, 'Release 1.5.2 is cut locally, but the push was refused: Push to main refused by the pre-push guard'))
        stop, _ = self.publish(deployed=False)
        self.assertIn('was pushed, but its deploy failed', str(stop))
        stop, _ = self.publish(site=('1.5.1', None, '1.5.1'))
        self.assertEqual((stop.code, str(stop)), (2, 'Release 1.5.2 was deployed, but the public site does not report it yet'))


class CommandTests(unittest.TestCase):
    """main(): every way a run can end leaves an exit status, a line in the run log and a printed summary."""

    def run_main(self, outcome, *arguments):
        def update(args):
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        def untouched(*args, **kwargs):  # fail closed: main() itself must reach neither Git nor the source
            raise AssertionError('the update was not replaced')
        notes, printed = [], io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            capture = Path(tmp)/'capture'
            with patch.object(update_site, 'update', update), patch.object(update_site.refresh, 'CAPTURE', capture), \
                    patch.object(update_site.refresh, 'git', untouched), patch.object(update_site.refresh, 'run', untouched), \
                    patch.object(update_site.refresh, 'say', lambda text: None), patch.object(update_site, 'notify', notes.append), \
                    patch.object(sys, 'argv', ['update_site.py', *arguments]), contextlib.redirect_stdout(printed):
                with self.assertRaises(SystemExit) as ended:
                    update_site.main()
            logged = [json.loads(line) for line in (capture/'update-runs.log').read_text(encoding='utf-8').splitlines()]
            self.assertFalse((capture/'update.lock').exists(), 'the lock is released however the run ends')
        self.assertEqual(len(logged), 1)
        self.assertRegex(logged[0].pop('at'), r'^\d{4}-\d\d-\d\dT')
        self.assertEqual(json.loads(printed.getvalue()), logged[0], 'the printed summary is the logged one')
        return ended.exception.code, logged[0], notes

    def test_a_finished_run_ends_cleanly_with_its_summary(self):
        code, summary, notes = self.run_main({'status': 'nothing_new', 'as_of': '2026-12-06', 'requests': 102})
        self.assertEqual((code, summary, notes), (0, {'status': 'nothing_new', 'as_of': '2026-12-06', 'requests': 102}, []))

    def test_the_outcome_is_shown_as_a_notification_when_asked(self):
        _, summary, notes = self.run_main({'status': 'published', 'version': '1.5.2', 'news': ['12 new singles']}, '--publish', '--notify')
        self.assertEqual(notes, ['Published as v1.5.2: 12 new singles.'])

    def test_a_stop_for_review_keeps_what_was_done_before_it(self):
        stop = Stop(2, 'The source revised ranking list(s)', {'status': 'staged', 'commit': 'abc1234', 'as_of': '2026-12-06'})
        code, summary, notes = self.run_main(stop, '--notify')
        self.assertEqual(code, 2)
        self.assertEqual(summary, {'status': 'stopped', 'done': 'staged', 'commit': 'abc1234', 'as_of': '2026-12-06',
                                   'reason': 'The source revised ranking list(s)'})
        self.assertEqual(notes, ['Stopped for review (new results were staged first): The source revised ranking list(s)'])

    def test_a_rejected_ranking_list_ends_the_run_with_status_2_after_the_release_and_says_so(self):
        left_out = ['Men 2026-12-01 (Malformed ranking row; snapshot rejected)']
        stop = Stop(2, RunTests.LEFT_OUT, {'status': 'published', 'version': '1.5.9', 'commit': 'abc1234', 'as_of': '2026-12-06',
                                           'rejected_rankings': left_out})
        code, summary, notes = self.run_main(stop, '--publish', '--notify')
        self.assertEqual(code, 2)
        self.assertEqual(summary, {'status': 'stopped', 'done': 'published', 'version': '1.5.9', 'commit': 'abc1234', 'as_of': '2026-12-06',
                                   'rejected_rankings': left_out, 'reason': RunTests.LEFT_OUT})
        self.assertEqual(notes, ['Stopped for review (v1.5.9 was published first): '+RunTests.LEFT_OUT])

    def test_a_run_that_could_not_start_and_one_that_failed_are_told_apart(self):
        code, summary, _ = self.run_main(Stop(3, 'Publishing runs from the checkout of develop; this one is on main'))
        self.assertEqual((code, summary['status'], summary['done']), (3, 'not_run', None))
        code, summary, _ = self.run_main(DataError('imports/matches.csv: stale provenance'))
        self.assertEqual((code, summary), (3, {'status': 'not_run', 'reason': 'imports/matches.csv: stale provenance'}))
        code, summary, _ = self.run_main(OSError('disk full'))
        self.assertEqual((code, summary), (3, {'status': 'failed', 'reason': 'OSError: disk full'}))

    def test_newer_scripts_restart_the_run_with_the_same_options_marked_as_restarted(self):
        class Replaced(Exception):
            """Stands for the process being replaced: the real call never returns."""

        def execve(program, arguments, environment):
            raise Replaced(program, arguments, environment.get(update_site.RESTARTED))
        with tempfile.TemporaryDirectory() as tmp:
            def restart(args):
                raise update_site.Restart
            with patch.object(update_site, 'update', restart), patch.object(update_site.refresh, 'CAPTURE', Path(tmp)), \
                    patch.object(update_site.refresh, 'say', lambda text: None), patch.object(update_site.os, 'execve', execve), \
                    patch.object(sys, 'argv', ['update_site.py', '--publish', '--notify']):
                with self.assertRaises(Replaced) as replaced:
                    update_site.main()
            self.assertFalse((Path(tmp)/'update.lock').exists(), 'the lock is released before the new process takes it')
            self.assertFalse((Path(tmp)/'update-runs.log').exists(), 'the restarted run writes the record')
        program, arguments, marked = replaced.exception.args
        self.assertEqual((program, arguments[0], Path(arguments[1]).name, arguments[2:], marked),
                         (sys.executable, sys.executable, 'update_site.py', ['--publish', '--notify'], '1'))


if __name__ == '__main__':
    unittest.main()
