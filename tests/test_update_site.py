"""The one-command update: what it repairs, when it publishes and when it stops (no network; real Git only in throwaway repositories)."""
import argparse
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import refresh  # noqa: E402
import update_site  # noqa: E402
from import_csv import DataError  # noqa: E402
from update_site import Stop  # noqa: E402

REFRESH = 'Refresh results through 2026-12-06: 90000 singles, 20 competitions checked'


def options(**given):
    return argparse.Namespace(**{'publish': False, 'deep': False, 'as_of': '2026-12-06', **given})


class RunTests(unittest.TestCase):
    """update() with the refresh, Git, the repairs and the release replaced by recorders."""
    STAGED = {'result': 'staged', 'commit': 'abc1234', 'requests': 150, 'news': ['12 new singles'], 'issues': []}
    QUIET = {'result': 'nothing_new', 'requests': 101, 'issues': []}

    def run_update(self, args, *, result=QUIET, branch='develop', own=(), other=(), checked='2026-11-29', dropped=(), repaired=(),
                   deployed=None, heads=None, before=(), publish=None, unreleased=None, unpushed='0'):
        self.calls, self.cycles, self.published, self.settled = [], [], [], []
        heads = iter(heads or ['aaa']*4)
        outcomes = list(result) if isinstance(result, list) else None  # one outcome per try of the cycle

        def git(*command):
            self.calls.append(command)
            if command == ('rev-parse', 'HEAD'):
                return next(heads)
            return {('branch', '--show-current'): branch, ('rev-list', '--count', 'origin/develop..HEAD'): unpushed}.get(command, '')

        def cycle(namespace):
            self.cycles.append(namespace)
            self.outcome = outcomes.pop(0) if outcomes is not None else result
            if isinstance(self.outcome, Exception):
                raise self.outcome
            return self.outcome

        def waiting():
            # What this run staged is on develop too by the time publishing is decided.
            outcome = getattr(self, 'outcome', None)
            mine = [*own, *([REFRESH] if isinstance(outcome, dict) and outcome['result'] == 'staged' else [])]
            return mine, list(other)
        self.outcome = None
        with patch.object(refresh, 'git', git), patch.object(refresh, 'run', cycle), patch.object(refresh, 'say', lambda text: None), \
                patch.object(update_site, 'wait_for_network', lambda: self.calls.append('network')), \
                patch.object(update_site, 'drop_unfinished', lambda: self.settled.append('dropped') or list(dropped)), \
                patch.object(update_site, 'repair', lambda: self.settled.append('repaired') or list(repaired)), \
                patch.object(update_site, 'checked_through', lambda: checked), patch.object(update_site, 'unreleased', unreleased or waiting), \
                patch.object(update_site, 'previous_issues', lambda log: set(before)), \
                patch.object(update_site, 'publish', publish or (lambda: self.published.append(True) or '1.7.1')), \
                patch.object(update_site, 'finish_deploy', lambda: deployed), patch.object(update_site, 'read_version', lambda root: '1.7.0'), \
                patch.object(update_site.time, 'sleep', lambda seconds: None), patch.dict(os.environ, {update_site.RESTARTED: '1'}):
            try:
                return update_site.update(args)
            except Stop as stop:
                return stop

    def test_nothing_new_ends_the_run_without_a_release(self):
        summary = self.run_update(options(publish=True))
        self.assertEqual((summary['status'], summary['requests'], self.published), ('nothing_new', 101, []))
        cycle = self.cycles[0]
        self.assertEqual((cycle.as_of, cycle.recheck_sheets, cycle.always, cycle.no_stage), ('2026-12-06', False, False, False))
        self.assertEqual(self.calls[:2], ['network', ('fetch', '--tags', 'origin', 'develop', 'main')],
                         'the run waits for the network, then fetches the branches and the release tags')
        self.assertIn(('merge', '--ff-only', 'origin/develop'), self.calls)

    def test_a_refresh_is_staged_and_published_only_when_asked(self):
        summary = self.run_update(options(), result=self.STAGED)
        self.assertEqual((summary['status'], summary['commit'], self.published), ('staged', 'abc1234', []))
        summary = self.run_update(options(publish=True), result=self.STAGED)
        self.assertEqual((summary['status'], summary['version'], summary['news'], self.published), ('published', '1.7.1', ['12 new singles'], [True]))

    def test_results_an_earlier_run_staged_and_could_not_publish_are_published_now(self):
        summary = self.run_update(options(publish=True), own=[REFRESH])  # nothing new this time
        self.assertEqual((summary['status'], summary['version'], self.published), ('published', '1.7.1', [True]))
        self.assertEqual(update_site.describe(summary), 'Published as v1.7.1: results that an earlier run had staged.')
        # Also when the archive is already checked through the cutoff and no cycle runs at all.
        summary = self.run_update(options(publish=True), own=[REFRESH], checked='2026-12-06')
        self.assertEqual((summary['status'], self.cycles, self.published), ('published', [], [True]))

    def test_a_refresh_never_carries_other_unreleased_work_to_the_public_site(self):
        summary = self.run_update(options(publish=True), result=self.STAGED, other=['Add a club page'])
        self.assertEqual((summary['status'], summary['waiting_for'], self.published), ('staged', ['Add a club page'], []))
        self.assertEqual(update_site.describe(summary),
                         'New results are staged but not published (12 new singles): 1 other unreleased commit(s) are waiting on develop.')
        # Other work alone is none of the update's business: nothing is published and nothing is reported as staged.
        summary = self.run_update(options(publish=True), other=['Add a club page'])
        self.assertEqual((summary['status'], self.published), ('nothing_new', []))

    def test_publishing_needs_the_develop_checkout_and_says_so_before_anything_is_touched(self):
        stop = self.run_update(options(publish=True), result=self.STAGED, branch='claude/data-refresh')
        self.assertEqual((stop.code, self.cycles, self.published), (3, [], []))
        summary = self.run_update(options(), result=self.STAGED, branch='claude/data-refresh')
        self.assertEqual((summary['status'], len(self.cycles)), ('staged', 1))  # staging alone works from any checkout at origin/develop
        self.assertNotIn(('merge', '--ff-only', 'origin/develop'), self.calls)

    def test_newer_scripts_pulled_into_the_checkout_restart_the_run_once(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(update_site.RESTARTED, None)
            with patch.object(refresh, 'git', lambda *c: {('branch', '--show-current'): 'develop'}.get(c, 'bbb' if c == ('rev-parse', 'HEAD') and seen.append(c) or len(seen) > 1 else 'aaa')), \
                    patch.object(update_site, 'wait_for_network', lambda: None), patch.object(update_site, 'drop_unfinished', lambda: []), \
                    patch.object(update_site, 'repair', lambda: []), patch.object(refresh, 'say', lambda text: None):
                seen = []
                with self.assertRaises(update_site.Restart):  # the merge moved HEAD from aaa to bbb
                    update_site.update(options())
        summary = self.run_update(options(), heads=['aaa', 'bbb'])  # already restarted: it goes on
        self.assertEqual(summary['status'], 'nothing_new')

    def test_what_was_repaired_is_part_of_the_record(self):
        summary = self.run_update(options(), dropped=['The cycle through 2026-11-29 was dropped.'], repaired=['An unpushed commit was pushed.'])
        self.assertEqual(summary['repaired'], ['The cycle through 2026-11-29 was dropped.', 'An unpushed commit was pushed.'])
        self.assertEqual(self.cycles[0].as_of, '2026-12-06', 'the run starts afresh at the current cutoff, not at the old one')

    def test_a_cutoff_already_checked_runs_no_cycle(self):
        summary = self.run_update(options(as_of='2026-11-29'))
        self.assertEqual((summary['status'], self.cycles), ('nothing_new', []))

    def test_a_stop_in_the_refresh_is_a_stop_for_review(self):
        stop = self.run_update(options(publish=True), result=DataError('check_reproducible_build.py failed: mismatch'))
        self.assertEqual((stop.code, self.published), (2, []))
        self.assertEqual(str(stop), 'The refresh through 2026-12-06 stopped: check_reproducible_build.py failed: mismatch')

    def test_a_source_that_does_not_answer_is_tried_again_and_then_left_for_the_next_run(self):
        stop = self.run_update(options(publish=True), result=refresh.SourceUnavailable('The source did not answer for any of the 20 queued competition(s)'))
        self.assertEqual((stop.code, stop.summary['retry'], len(self.cycles), self.published), (3, True, 3, []))
        self.assertIn('did not answer in 3 tries', str(stop))
        stop = self.run_update(options(), result=urllib.error.URLError('nodename nor servname provided'))
        self.assertEqual((stop.code, len(self.cycles)), (3, 3))

    def test_results_whose_push_timed_out_are_pushed_before_the_cycle_is_tried_again(self):
        timed_out = DataError('git push origin HEAD:develop failed: timed out after 600 seconds')
        summary = self.run_update(options(publish=True), result=[timed_out, {'result': 'already_staged', 'as_of': '2026-12-06'}],
                                  unpushed='1', own=[REFRESH])
        self.assertEqual((len(self.cycles), self.settled, summary['status'], self.published), (2, ['dropped', 'repaired']*2, 'published', [True]),
                         'the committed results are settled again, as a new run would, then published')
        self.run_update(options(publish=True), result=[timed_out, self.QUIET])
        self.assertEqual(self.settled, ['dropped', 'repaired'], 'only the settling every run starts with: nothing is unpushed')

    def test_a_push_to_develop_while_the_run_waited_to_publish_is_met_by_deciding_again(self):
        tries = []

        def publish():
            tries.append(True)
            if len(tries) == 1:
                raise update_site.Moved('develop moved on GitHub while the run waited; what to publish is decided again.')
            return '1.7.1'
        summary = self.run_update(options(publish=True), result=self.STAGED, publish=publish)
        self.assertEqual((summary['status'], summary['version'], len(tries)), ('published', '1.7.1', 2))
        # The other session pushed feature work: the results wait with it, as they would have from the start.
        decided = iter([([REFRESH], []), ([REFRESH], ['Add a club page'])])
        summary = self.run_update(options(publish=True), result=self.STAGED, publish=lambda: (_ for _ in ()).throw(update_site.Moved('moved')),
                                  unreleased=lambda: next(decided))
        self.assertEqual((summary['status'], summary['waiting_for']), ('staged', ['Add a club page']))
        # The other session released develop, these results with it.
        decided = iter([([REFRESH], []), ([], [])])
        summary = self.run_update(options(publish=True), result=self.STAGED, publish=lambda: (_ for _ in ()).throw(update_site.Moved('moved')),
                                  unreleased=lambda: next(decided))
        self.assertEqual((summary['status'], summary['version']), ('published', '1.7.0'))
        # A develop that never stops moving is left for the next run.
        stop = self.run_update(options(publish=True), result=self.STAGED, publish=lambda: (_ for _ in ()).throw(update_site.Moved('moved')))
        self.assertEqual((stop.code, stop.summary['retry'], stop.summary['commit']), (3, True, 'abc1234'))

    def test_what_needs_a_person_is_reported_after_everything_else_is_published(self):
        changed = {'key': 'changed:874', 'level': 'act', 'text': 'Competition 874 stays as archived: a published result changed.'}
        stop = self.run_update(options(publish=True), result={**self.STAGED, 'issues': [changed]})
        self.assertEqual((stop.code, stop.summary['status'], stop.summary['version'], stop.summary['attention'], self.published),
                         (2, 'published', '1.7.1', [changed['text']], [True]))
        self.assertEqual((str(stop), stop.summary['issue_keys']), (changed['text'], ['changed:874']))
        stop = self.run_update(options(publish=True), result={**self.QUIET, 'issues': [changed]}, before=['changed:874'])
        self.assertEqual((stop.code, stop.summary['status'], self.published), (2, 'nothing_new', []), 'what needs a person is told every time')

    def test_what_nobody_can_act_on_is_a_note_and_a_broken_list_is_told_once(self):
        club = {'key': 'club:ΜΓΣ ΠΑΝΣΕΡΡΑΪΚΟΣ', 'level': 'info', 'text': 'Ranking rows left without a club (ΜΓΣ ΠΑΝΣΕΡΡΑΪΚΟΣ).'}
        delisted = {'key': 'delisted:3', 'level': 'once', 'text': 'Competition 3 is no longer listed; it is kept as archived.'}
        summary = self.run_update(options(publish=True), result={**self.STAGED, 'issues': [club]})
        self.assertEqual((summary['status'], summary['notices'], summary['issue_keys']), ('published', [club['text']], [club['key']]))
        self.assertEqual(update_site.describe(summary), f"Published as v1.7.1: 12 new singles. Note: {club['text']}")
        stop = self.run_update(options(publish=True), result={**self.STAGED, 'issues': [club, delisted]}, before=[club['key']])
        self.assertEqual((stop.code, stop.summary['attention'], stop.summary['notices']), (2, [delisted['text']], [club['text']]))
        summary = self.run_update(options(publish=True), result={**self.STAGED, 'issues': [club, delisted]}, before=[club['key'], delisted['key']])
        self.assertEqual((summary['status'], summary['notices']), ('published', [club['text'], delisted['text']]), 'told once, then a note')

    def test_a_competition_the_source_did_not_answer_for_is_told_only_when_it_happens_again(self):
        silent = {'key': 'unanswered:874', 'level': 'retry', 'text': 'Competition 874 could not be checked, because the source did not answer.'}
        summary = self.run_update(options(publish=True), result={**self.STAGED, 'issues': [silent]})
        self.assertEqual((summary['status'], summary['notices']), ('published', [silent['text']]))
        stop = self.run_update(options(publish=True), result={**self.STAGED, 'issues': [silent]}, before=[silent['key']])
        self.assertEqual((stop.code, stop.summary['attention']), (2, [silent['text']]))

    def test_the_deep_pass_reads_every_sheet_again(self):
        self.run_update(options(deep=True))
        self.assertTrue(self.cycles[0].recheck_sheets)

    def test_a_release_that_never_reached_the_site_is_deployed_again_when_nothing_else_is_waiting(self):
        note = 'Release 1.7.0 had not reached the public site; it is deployed now.'
        summary = self.run_update(options(publish=True), deployed=note)
        self.assertEqual((summary['status'], summary['version'], summary['repaired']), ('published', '1.7.0', [note]))
        self.assertEqual(self.run_update(options(), deployed=note)['status'], 'nothing_new', 'only a publishing run looks at the site')


QUIET = ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid']


def sh(cwd, *args):
    return subprocess.run(['git', *QUIET, *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


class RepairTests(unittest.TestCase):
    """What a run that was cut short leaves behind, in real repositories: a clone on develop with a local 'origin'."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.origin, self.clone, self.other = (Path(tmp.name)/name for name in ('origin.git', 'clone', 'other'))
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(self.origin)], check=True)
        subprocess.run(['git', 'clone', '-q', str(self.origin), str(self.clone)], check=True, capture_output=True)
        for name, text in (('VERSION', '1.0.0\n'), ('CHANGELOG.md', '# Changelog\n'), ('README.md', 'coverage\n'),
                           ('imports/matches.csv', 'id\n1\n'), ('data/import-plan.json', '{"plan": 1}\n'), ('src/app.js', '// app\n')):
            (self.clone/name).parent.mkdir(parents=True, exist_ok=True)
            (self.clone/name).write_text(text)
        sh(self.clone, 'add', '.')
        sh(self.clone, 'commit', '-q', '-m', 'Release 1.0.0')
        sh(self.clone, 'branch', '-M', 'develop')
        sh(self.clone, 'push', '-q', 'origin', 'develop', 'develop:main')
        for patcher in (patch.object(refresh, 'ROOT', self.clone), patch.object(update_site, 'ROOT', self.clone),
                        patch.dict(os.environ, {'GIT_AUTHOR_NAME': 'T', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
                                                'GIT_COMMITTER_NAME': 'T', 'GIT_COMMITTER_EMAIL': 't@example.invalid'})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def commit(self, files, message, folder=None):
        folder = folder or self.clone
        for name, text in files.items():
            (folder/name).parent.mkdir(parents=True, exist_ok=True)
            (folder/name).write_text(text)
        sh(folder, 'add', '.')
        sh(folder, 'commit', '-q', '-m', message)

    def remote(self, ref='develop'):
        return sh(self.origin, 'log', '--format=%s', ref).splitlines()

    def test_a_results_commit_that_could_not_be_pushed_is_pushed(self):
        self.commit({'imports/matches.csv': 'id\n1\n2\n', 'README.md': 'coverage 2\n'}, REFRESH)
        self.assertEqual(self.remote(), ['Release 1.0.0'])
        done = update_site.repair()
        self.assertEqual((self.remote(), done), ([REFRESH, 'Release 1.0.0'], ['The results an earlier run committed and could not push are on develop now.']))
        self.assertEqual(update_site.repair(), [], 'nothing is left to repair')
        self.assertEqual(update_site.unreleased(), ([REFRESH], []), 'and the commit is recognised as the update\'s own, ready to publish')

    def test_a_results_commit_is_placed_on_top_of_work_that_reached_develop_meanwhile(self):
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        subprocess.run(['git', 'clone', '-q', '-b', 'develop', str(self.origin), str(self.other)], check=True, capture_output=True)
        self.commit({'src/app.js': '// a feature\n'}, 'Add a club page', self.other)
        sh(self.other, 'push', '-q', 'origin', 'develop')
        sh(self.clone, 'fetch', '-q', 'origin')
        update_site.repair()
        self.assertEqual(self.remote(), [REFRESH, 'Add a club page', 'Release 1.0.0'])
        self.assertEqual(update_site.unreleased(), ([REFRESH], ['Add a club page']))

    def test_a_results_commit_that_conflicts_with_newer_work_is_left_for_a_person(self):
        self.commit({'README.md': 'coverage 2\n'}, REFRESH)
        subprocess.run(['git', 'clone', '-q', '-b', 'develop', str(self.origin), str(self.other)], check=True, capture_output=True)
        self.commit({'README.md': 'a new section\n'}, 'Rewrite the README', self.other)
        sh(self.other, 'push', '-q', 'origin', 'develop')
        sh(self.clone, 'fetch', '-q', 'origin')
        with self.assertRaisesRegex(Stop, 'could not be placed on top of newer work on develop'):
            update_site.repair()
        self.assertEqual((sh(self.clone, 'log', '-1', '--format=%s'), sh(self.clone, 'status', '--porcelain')), (REFRESH, ''),
                         'the commit is still there and the rebase was undone')

    def another_session_pushes(self, files, message):
        if not self.other.exists():
            subprocess.run(['git', 'clone', '-q', '-b', 'develop', str(self.origin), str(self.other)], check=True, capture_output=True)
        sh(self.other, 'pull', '-q', '--ff-only')
        self.commit(files, message, self.other)
        sh(self.other, 'push', '-q', 'origin', 'develop')

    def test_results_are_pushed_on_top_of_work_another_session_pushed_while_the_cycle_ran(self):
        self.another_session_pushes({'src/app.js': '// a feature\n'}, 'Add a club page')  # after this checkout last fetched
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        with patch.object(refresh, 'say', lambda text: None):
            commit = refresh.push_staged(['imports/matches.csv'])
        self.assertEqual(self.remote(), [REFRESH, 'Add a club page', 'Release 1.0.0'])
        self.assertEqual(commit, sh(self.clone, 'rev-parse', 'HEAD'), 'the commit that reached develop is the one to wait for')
        self.assertEqual(sh(self.origin, 'rev-parse', 'develop'), commit)

    def test_results_are_not_placed_on_newer_work_that_changed_the_same_data(self):
        self.another_session_pushes({'imports/matches.csv': 'id\n1\n3\n'}, 'Recover a match')
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        with patch.object(refresh, 'say', lambda text: None), \
                self.assertRaisesRegex(DataError, 'changed data the results change too, first imports/matches.csv; the results are committed here, unpushed'):
            refresh.push_staged(['imports/matches.csv'])
        self.assertEqual(self.remote(), ['Recover a match', 'Release 1.0.0'])
        self.assertEqual((sh(self.clone, 'log', '-1', '--format=%s'), sh(self.clone, 'status', '--porcelain')), (REFRESH, ''))

    def test_results_are_placed_on_newer_work_that_changed_only_other_files_such_as_the_readme(self):
        self.another_session_pushes({'README.md': 'coverage\n\na new section\n'}, 'Add a section to the README')
        self.commit({'imports/matches.csv': 'id\n1\n2\n', 'data/import-plan.json': '{"plan": 2}\n'}, REFRESH)
        with patch.object(refresh, 'say', lambda text: None):
            refresh.push_staged(['imports/matches.csv', 'data/import-plan.json', 'README.md'])
        self.assertEqual(self.remote(), [REFRESH, 'Add a section to the README', 'Release 1.0.0'], 'Git merges the rest and stops on a conflict')

    def test_a_later_run_holds_back_results_made_from_data_that_newer_work_changed(self):
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        self.another_session_pushes({'imports/matches.csv': 'id\n1\n3\n'}, 'Recover a match')
        sh(self.clone, 'fetch', '-q', 'origin')
        with self.assertRaisesRegex(Stop, 'change data that newer work on develop changed too, first imports/matches.csv; '
                                          'they are still in this checkout, unpushed'):
            update_site.repair()
        self.assertEqual((self.remote(), sh(self.clone, 'log', '-1', '--format=%s')), (['Recover a match', 'Release 1.0.0'], REFRESH),
                         'the same rule as within the run: nothing pushed, nothing dropped')

    def test_a_push_the_network_refused_is_not_mistaken_for_newer_work(self):
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        sh(self.clone, 'remote', 'set-url', 'origin', str(self.origin.parent/'gone.git'))
        with self.assertRaisesRegex(DataError, 'git push origin HEAD:develop failed'):
            refresh.push_staged(['imports/matches.csv'])

    def test_a_publish_that_finds_develop_moved_brings_the_checkout_up_to_date_and_decides_again(self):
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        sh(self.clone, 'push', '-q', 'origin', 'develop')
        head = sh(self.clone, 'rev-parse', 'HEAD')
        update_site.caught_up(head)  # nothing moved: nothing happens
        self.another_session_pushes({'src/app.js': '// a feature\n'}, 'Add a club page')
        with self.assertRaises(update_site.Moved):
            update_site.caught_up(head)
        self.assertEqual(sh(self.clone, 'log', '-1', '--format=%s'), 'Add a club page', 'the checkout is at develop on GitHub')
        self.assertEqual(update_site.unreleased(), ([REFRESH], ['Add a club page']), 'and now the results wait with the feature')

    def test_a_release_that_could_not_be_pushed_is_dropped_with_its_tag(self):
        self.commit({'imports/matches.csv': 'id\n1\n2\n'}, REFRESH)
        sh(self.clone, 'push', '-q', 'origin', 'develop')
        self.commit({'VERSION': '1.0.1\n', 'CHANGELOG.md': '# Changelog\n\n## 1.0.1\n'}, 'Release 1.0.1')
        sh(self.clone, 'tag', '-a', 'v1.0.1', '-m', 'Release 1.0.1')
        done = update_site.repair()
        self.assertEqual(done, ['Release 1.0.1, which an earlier run cut and could not push, was dropped; it is cut again when the results are published.'])
        self.assertEqual((sh(self.clone, 'log', '-1', '--format=%s'), sh(self.clone, 'tag', '--list'), (self.clone/'VERSION').read_text()),
                         (REFRESH, '', '1.0.0\n'))
        self.assertEqual(update_site.unreleased(), ([REFRESH], []), 'the results are still waiting, and will be released')

    def test_files_an_interrupted_release_left_half_written_are_put_back(self):
        (self.clone/'VERSION').write_text('1.0.1\n')
        (self.clone/'CHANGELOG.md').write_text('# Changelog\n\n## 1.0.1\n')
        self.assertEqual(update_site.repair(), ['Files that an interrupted release had left half written were put back.'])
        self.assertEqual(sh(self.clone, 'status', '--porcelain'), '')

    def test_a_commit_the_update_did_not_make_is_never_pushed_or_dropped(self):
        self.commit({'src/app.js': '// work in progress\n'}, 'Try a new layout')
        with self.assertRaisesRegex(Stop, r'holds 1 commit\(s\) that are not on GitHub and that the update did not make \(first: "Try a new layout"\)'):
            update_site.repair()
        self.assertEqual((self.remote(), sh(self.clone, 'log', '-1', '--format=%s')), (['Release 1.0.0'], 'Try a new layout'))
        # Neither is a commit that only looks like a refresh by its subject, nor a "release" that changes code.
        sh(self.clone, 'reset', '-q', '--hard', 'origin/develop')
        self.commit({'src/app.js': '// smuggled\n'}, REFRESH)
        with self.assertRaisesRegex(Stop, 'that the update did not make'):
            update_site.repair()
        sh(self.clone, 'reset', '-q', '--hard', 'origin/develop')
        self.commit({'VERSION': '9.9.9\n', 'src/app.js': '// smuggled\n'}, 'Release 9.9.9')
        with self.assertRaisesRegex(Stop, 'that the update did not make'):
            update_site.repair()

    def cycles(self, *names):
        folder = self.clone.parent/'cycles'
        for name, note in names:
            (folder/name/'cache').mkdir(parents=True)
            if note is not None:
                (folder/name/'cycle.json').write_text(note)
        return folder

    def test_a_cycle_that_was_cut_short_is_dropped_with_what_it_had_half_written(self):
        cycles = self.cycles(('2026-11-22', '{"staged": "abc"}'), ('2026-11-29', '{"as_of": "2026-11-29"}'), ('2026-12-01', ''))
        (self.clone/'imports/matches.csv').write_text('id\n1\n2\n')           # a promotion that got part of the way
        (self.clone/'imports/fixtures.csv.tmp').write_text('partial')          # a write that was cut off
        (self.clone/'data/import-plan.json').write_text('{"plan": 2}\n')       # the cycle's own plan
        with patch.object(refresh, 'CYCLES', cycles):
            self.assertEqual([folder.name for folder in update_site.unfinished(cycles)], ['2026-11-29', '2026-12-01'],
                             'a note that cannot be read marks a cycle that did not finish')
            done = update_site.drop_unfinished()
            self.assertEqual(done, ['The cycle through 2026-11-29, 2026-12-01, which an earlier run did not finish, was dropped; this run reads everything again.'])
            self.assertEqual(update_site.drop_unfinished(), [])
        self.assertEqual(sorted(p.name for p in cycles.iterdir()), ['2026-11-22'], 'a finished cycle keeps its evidence')
        self.assertEqual((sh(self.clone, 'status', '--porcelain'), (self.clone/'imports/matches.csv').read_text()), ('', 'id\n1\n'))

    def test_a_cycle_whose_results_were_committed_is_finished_and_keeps_its_evidence(self):
        # The run committed the cycle's results and then ended: in the push, or while it waited for GitHub.
        plan = '{"kind": "refresh", "as_of": "2026-12-06", "created_at": "2026-12-07T05:31:00+00:00"}\n'
        self.commit({'imports/matches.csv': 'id\n1\n2\n', 'data/import-plan.json': plan}, REFRESH)
        cycles = self.cycles(('2026-12-06', '{"as_of": "2026-12-06", "created_at": "2026-12-07T05:31:00+00:00"}'),
                             ('2026-11-29', '{"as_of": "2026-11-29", "created_at": "2026-11-30T05:31:00+00:00"}'))
        (cycles/'2026-12-06'/'cache'/'evidence.json').write_text('{}')
        (cycles/'2026-12-06'/'staged').mkdir()
        with patch.object(refresh, 'CYCLES', cycles):
            done = update_site.drop_unfinished()
        self.assertEqual(done, ['The cycle through 2026-12-06, whose results an earlier run had committed, was marked finished; its evidence is kept.',
                                'The cycle through 2026-11-29, which an earlier run did not finish, was dropped; this run reads everything again.'])
        kept = cycles/'2026-12-06'
        self.assertEqual((json.loads((kept/'cycle.json').read_text())['staged'], (kept/'cache'/'evidence.json').exists(), (kept/'staged').exists()),
                         (sh(self.clone, 'rev-parse', 'HEAD'), True, False), 'marked staged, the cache kept, the working copies dropped')
        self.assertTrue((kept/'plan.json').exists())
        self.assertFalse((cycles/'2026-11-29').exists())
        self.assertEqual(update_site.repair(), ['The results an earlier run committed and could not push are on develop now.'])
        self.assertEqual(self.remote()[0], REFRESH)
        # A later cycle that started in the same second as the committed plan is not the one whose results were committed.
        self.assertFalse(update_site.committed(self.cycles(('2026-12-13', '{"as_of": "2026-12-13", "created_at": "2026-12-07T05:31:00+00:00"}'))/'2026-12-13'))

    def test_a_checkout_with_other_changes_is_left_exactly_as_it_is(self):
        cycles = self.cycles(('2026-11-29', '{"as_of": "2026-11-29"}'))
        (self.clone/'imports/matches.csv').write_text('id\n1\n2\n')
        (self.clone/'src/app.js').write_text('// someone is working here\n')
        with patch.object(refresh, 'CYCLES', cycles):
            self.assertEqual(update_site.drop_unfinished(), [])
        self.assertTrue((cycles/'2026-11-29').exists())
        self.assertEqual((self.clone/'imports/matches.csv').read_text(), 'id\n1\n2\n')


class HelperTests(unittest.TestCase):
    def test_only_one_run_at_a_time_and_a_lock_nobody_holds_is_taken_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp)/'capture'/'update.lock'
            mine = f'{os.getpid()} {update_site.started(os.getpid())}'
            with update_site.single_run(lock):
                self.assertEqual(lock.read_text(), mine, 'the number of the process and when it started')
                with self.assertRaises(Stop) as held:
                    with update_site.single_run(lock):
                        pass
                self.assertEqual((held.exception.code, held.exception.summary), (3, {'retry': True}), 'the next daily start tries again')
            self.assertFalse(lock.exists())
            for left_behind in ('999999999', '', 'not a number', '999999999 Mon Dec 14 07:30:05 2026'):  # no such process; no number
                lock.write_text(left_behind)
                with update_site.single_run(lock):
                    self.assertEqual(lock.read_text(), mine)
            # A lock written by an older version has no start time: once older than any run lasts, its number may be another's.
            lock.write_text(str(os.getpid()))
            old = time.time()-13*3600
            os.utime(lock, (old, old))
            with update_site.single_run(lock):
                pass

    def test_a_run_that_is_still_going_is_never_taken_over_however_long_the_mac_slept(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp)/'update.lock'
            lock.write_text(f'{os.getpid()} {update_site.started(os.getpid())}')  # a run started yesterday and still alive
            old = time.time()-30*3600
            os.utime(lock, (old, old))
            with self.assertRaisesRegex(Stop, f'Another update is running \\(process {os.getpid()}\\)'):
                with update_site.single_run(lock):
                    pass
            # The same number, given to a process that started at another time: the run that held it is gone.
            lock.write_text(f'{os.getpid()} Thu Jan  1 00:00:00 1970')
            with update_site.single_run(lock):
                self.assertTrue(lock.read_text().startswith(f'{os.getpid()} '))
        self.assertIsNone(update_site.started(999999999), 'no such process')

    def test_the_start_of_a_run_reads_the_same_whatever_the_locale_and_time_zone_of_whoever_asks(self):
        here = update_site.started(os.getpid())
        with patch.dict(os.environ, {'LC_ALL': 'el_GR.UTF-8', 'LANG': 'el_GR.UTF-8', 'TZ': 'Asia/Tokyo'}):
            self.assertEqual(update_site.started(os.getpid()), here)
        self.assertRegex(here, r'^[A-Z][a-z]{2} [A-Z][a-z]{2} +\d+ \d\d:\d\d:\d\d \d{4}$')

    def test_a_lock_held_by_a_process_of_another_user_counts_as_a_running_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp)/'update.lock'
            lock.write_text('4242')

            def not_ours(pid, signal):
                raise PermissionError
            with patch.object(update_site.os, 'kill', not_ours), self.assertRaisesRegex(Stop, r'Another update is running \(process 4242\)'):
                with update_site.single_run(lock):
                    pass

    def test_every_outcome_has_a_plain_sentence(self):
        say = update_site.describe
        self.assertEqual(say({'status': 'published', 'version': '1.5.2', 'news': ['12 new singles', '3 new team fixtures']}),
                         'Published as v1.5.2: 12 new singles; 3 new team fixtures.')
        self.assertEqual(say({'status': 'nothing_new', 'requests': 102}), 'Nothing new at the source. Nothing was changed.')
        self.assertEqual(say({'status': 'staged', 'news': ['12 new singles']}), 'New results are staged but not published (12 new singles): publishing was not asked for.')
        self.assertEqual(say({'status': 'stopped', 'reason': '1 competition(s) could not be checked'}), 'Please look: 1 competition(s) could not be checked')
        self.assertEqual(say({'status': 'stopped', 'done': 'published', 'version': '1.5.2', 'reason': 'a ranking list was not taken over'}),
                         'Please look (v1.5.2 was published first): a ranking list was not taken over')
        self.assertEqual(say({'status': 'not_run', 'reason': 'GitHub could not be reached for 10 minutes', 'retry': True}),
                         'Could not run: GitHub could not be reached for 10 minutes It will be tried again on the next run.')
        self.assertEqual(say({'status': 'failed', 'reason': 'OSError: disk full'}), 'Failed part-way: OSError: disk full')

    def test_each_run_is_added_to_the_run_log_and_leaves_a_heartbeat_outside_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, state = Path(tmp)/'capture'/'update-runs.log', Path(tmp)/'state'
            update_site.log_run({'status': 'nothing_new'}, log, now='2026-12-07T07:31:00+02:00')
            update_site.log_run({'status': 'published', 'version': '1.5.2', 'news': ['Πάτρα']}, log, now='2026-12-14T07:40:00+02:00')
            lines = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
            update_site.heartbeat({'status': 'not_run'}, state, now='2026-12-07T07:31:00+02:00')
            self.assertEqual((json.loads((state/'last-run.json').read_text()), (state/'last-ok').exists()),
                             ({'at': '2026-12-07T07:31:00+02:00', 'status': 'not_run'}, False), 'a run that could not run is no sign of life')
            update_site.heartbeat({'status': 'nothing_new'}, state, now='2026-12-08T07:31:00+02:00')
            self.assertEqual((state/'last-ok').read_text(), '2026-12-08T07:31:00+02:00\n')
            update_site.heartbeat({'status': 'published'}, Path(tmp)/'capture'/'update-runs.log'/'not-a-folder')  # cannot be written: no error
        self.assertEqual(lines, [{'at': '2026-12-07T07:31:00+02:00', 'status': 'nothing_new'},
                                 {'at': '2026-12-14T07:40:00+02:00', 'status': 'published', 'version': '1.5.2', 'news': ['Πάτρα']}])
        with patch.dict(os.environ, {'GREEK_TT_STATE': '/somewhere/else'}):
            self.assertEqual(update_site.state_folder(), Path('/somewhere/else'))

    def test_a_run_log_that_cannot_be_written_does_not_end_the_run_unseen(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocked = Path(tmp)/'a-file'
            blocked.write_text('')
            with contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertFalse(update_site.log_run({'status': 'published'}, blocked/'update-runs.log'))
            self.assertIn('could not be added to the run log', said.getvalue())

    def test_the_outcome_is_reported_to_github_with_nothing_but_the_status_and_two_times(self):
        asked = []
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            (state/'last-ok').write_text('2026-12-14T09:04:32+02:00\n')
            scheduled = {key: value for key, value in os.environ.items() if key not in ('GREEK_TT_CAPTURE', 'GREEK_TT_STATE')}
            with patch.dict(os.environ, scheduled, clear=True), patch.object(update_site, 'gh', lambda *args: asked.append(args) or True):
                self.assertTrue(update_site.report_to_github({'status': 'stopped', 'reason': 'a path on this Mac'}, state,
                                                             now='2026-12-21T08:10:00+02:00'))
            with patch.dict(os.environ, scheduled, clear=True), \
                    patch.object(update_site.subprocess, 'run', lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError('gh'))):
                self.assertFalse(update_site.report_to_github({'status': 'published'}, Path(tmp)/'none'), 'a report that cannot be sent is no error')
            for scratch in ('GREEK_TT_CAPTURE', 'GREEK_TT_STATE'):
                with patch.dict(os.environ, {scratch: tmp}), patch.object(update_site, 'gh', lambda *args: asked.append(('scratch', *args))):
                    self.assertFalse(update_site.report_to_github({'status': 'published'}, state), f'a run with its own {scratch} never reports')
        self.assertEqual(asked, [('variable', 'set', 'WEEKLY_UPDATE_STATUS', '--body',
                                  '{"at": "2026-12-21T08:10:00+02:00", "last_ok": "2026-12-14T09:04:32+02:00", "retry": false, "status": "stopped"}')])

    def test_a_week_is_done_once_a_run_has_finished_since_the_chosen_weekday_began(self):
        zone = dt.timezone(dt.timedelta(hours=2))
        wednesday = dt.datetime(2026, 12, 9, 7, 30, tzinfo=zone)
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'update-runs.log'
            self.assertFalse(update_site.week_done(log, 1, wednesday))
            entries = [('2026-11-30T07:31:00+02:00', 'published'), ('2026-12-07T07:31:00+02:00', 'not_run'), ('2026-12-08T07:31:00+02:00', 'failed')]
            log.write_text('not json\n'+''.join(json.dumps({'at': at, 'status': status})+'\n' for at, status in entries))
            self.assertFalse(update_site.week_done(log, 1, wednesday), 'Monday and Tuesday could not run: Wednesday tries again')
            with log.open('a') as more:
                more.write(json.dumps({'at': '2026-12-09T07:35:00+02:00', 'status': 'nothing_new'})+'\n')
            self.assertTrue(update_site.week_done(log, 1, wednesday.replace(hour=8)))
            self.assertTrue(update_site.week_done(log, 1, dt.datetime(2026, 12, 13, 23, 0, tzinfo=zone)), 'still the same week on Sunday')
            self.assertFalse(update_site.week_done(log, 1, dt.datetime(2026, 12, 14, 7, 30, tzinfo=zone)), 'the next Monday is a new week')
            self.assertFalse(update_site.week_done(log, 4, dt.datetime(2026, 12, 10, 7, 30, tzinfo=zone)), 'a week that starts on Thursday')

    def test_the_notification_and_the_dialog_quote_their_text_and_never_fail_the_run(self):
        calls, opened = [], []
        done_ = type('Done', (), {'returncode': 0})()
        with patch.object(update_site.sys, 'platform', 'darwin'), patch.object(update_site.subprocess, 'run', lambda *a, **k: calls.append(a[0]) or done_), \
                patch.object(update_site.subprocess, 'Popen', lambda command, **k: opened.append((command, k.get('start_new_session')))):
            self.assertTrue(update_site.notify('Stopped: the "2010" club \\ again'))
            self.assertTrue(update_site.alert('Please look: "874"'))
        self.assertEqual(calls, [['osascript', '-e', 'display notification "Stopped: the \\"2010\\" club \\\\ again" with title "Greek TT Archive"']])
        self.assertEqual(opened, [(['osascript', '-e', 'display alert "Greek TT Archive: the update needs you" message "Please look: \\"874\\"" '
                                    'as warning giving up after 86400'], True)], 'the dialog is left running on its own, so it outlives the run')

        def missing(*a, **k):
            raise FileNotFoundError('osascript')
        with patch.object(update_site.sys, 'platform', 'darwin'), patch.object(update_site.subprocess, 'run', missing), \
                patch.object(update_site.subprocess, 'Popen', missing):
            self.assertEqual((update_site.notify('x'), update_site.alert('x')), (False, False))
        with patch.object(update_site.sys, 'platform', 'linux'), patch.object(update_site.subprocess, 'run', missing):
            self.assertEqual((update_site.notify('x'), update_site.alert('x')), (False, False))

    def test_trouble_with_the_network_is_told_from_trouble_with_the_data(self):
        trouble = update_site.network_trouble
        for error in (refresh.SourceUnavailable('no answer'), urllib.error.URLError('nodename nor servname provided'), TimeoutError(),
                      urllib.error.HTTPError('u', 503, 'Service Unavailable', None, None), DataError('git push origin HEAD:develop failed: fatal: unable to access'),
                      DataError('import_rankings.py failed: ttscore.SourceAccessError: Network retrieval failed: /customer_ranking.php')):
            self.assertTrue(trouble(error), repr(error))
        for error in (urllib.error.HTTPError('u', 404, 'Not Found', None, None), DataError('Event 874: published matches record differs'), OSError('disk full')):
            self.assertFalse(trouble(error), repr(error))

    def test_a_run_waits_for_the_network_and_gives_up_after_the_time_allowed(self):
        answers, naps, clock = iter([1, 1, 0]), [], [0.0]
        done_ = lambda code: type('Done', (), {'returncode': code, 'stderr': 'fatal: unable to access: Could not resolve host: github.com'})()  # noqa: E731

        def nap(seconds):
            naps.append(seconds)
            clock[0] += seconds
        with patch.object(update_site.subprocess, 'run', lambda *a, **k: done_(next(answers))), patch.object(update_site.time, 'sleep', nap), \
                patch.object(update_site.time, 'monotonic', lambda: clock[0]):
            update_site.wait_for_network()
            self.assertEqual(naps, [20, 20])
            with patch.object(update_site.subprocess, 'run', lambda *a, **k: done_(1)), self.assertRaises(Stop) as stopped:
                update_site.wait_for_network(minutes=1)
        self.assertEqual((stopped.exception.code, stopped.exception.summary), (3, {'retry': True}))
        self.assertIn('GitHub could not be reached for 1 minutes: fatal: unable to access', str(stopped.exception))

    def test_a_run_reads_the_issues_the_last_run_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'update-runs.log'
            self.assertEqual(update_site.previous_issues(log), set())
            log.write_text(json.dumps({'status': 'published', 'issue_keys': ['club:X', 'delisted:3']})+'\nnot json\n'
                           + json.dumps({'status': 'not_run', 'reason': 'no network'})+'\n')
            self.assertEqual(update_site.previous_issues(log), {'club:X', 'delisted:3'}, 'a run that could not run is skipped')
            with log.open('a') as more:
                more.write(json.dumps({'status': 'nothing_new', 'issue_keys': []})+'\n')
            self.assertEqual(update_site.previous_issues(log), set())

    def test_a_scheduled_run_keeps_the_mac_awake_while_it_lasts(self):
        started = []
        with patch.object(update_site.sys, 'platform', 'darwin'), patch.object(update_site.subprocess, 'Popen', lambda command, **k: started.append(command)):
            update_site.stay_awake()
        self.assertEqual(started, [['/usr/bin/caffeinate', '-i', '-s', '-w', str(os.getpid())]],
                         'awake while idle, and with the lid shut while on power; the guard ends with this process')
        with patch.object(update_site.sys, 'platform', 'linux'):
            self.assertIsNone(update_site.stay_awake())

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
        return {'name': name, 'status': status, 'conclusion': conclusion, 'databaseId': 7}

    def test_it_waits_until_the_named_workflow_has_finished_for_the_commit(self):
        other = self.run_of('completed', 'failure', name='Validate archive')
        result, asked, naps = self.workflow([], None, [other, self.run_of('in_progress')], [other, self.run_of('completed', 'success')])
        self.assertTrue(result, 'another workflow failing does not decide this one')
        self.assertEqual((len(asked), naps), (4, [20, 20, 20]))
        self.assertEqual(asked[0][:5], ['gh', 'run', 'list', '--commit', 'abc1234def'])

    def test_a_failed_run_is_reported_as_failed(self):
        self.assertFalse(self.workflow([self.run_of('completed', 'failure')])[0])
        self.assertFalse(self.workflow([self.run_of('completed', 'success'), self.run_of('completed', 'cancelled')])[0])

    def test_a_broken_gh_stops_the_wait_at_once_and_says_why(self):
        def run(command, **kwargs):
            return done(1, '', 'To get started with GitHub CLI, please run:  gh auth login')
        with patch.object(update_site.subprocess, 'run', run), patch.object(update_site.time, 'sleep', lambda s: None), \
                self.assertRaises(Stop) as stopped:
            update_site.wait_for_workflow('abc1234def', update_site.DEPLOY)
        self.assertEqual(stopped.exception.code, 2, 'a person has to sign gh in again; waiting would only look like a slow GitHub')
        self.assertIn('The GitHub command line (gh) failed: To get started with GitHub CLI, please run:  gh auth login', str(stopped.exception))
        self.assertIn(f'could not ask GitHub about "{update_site.DEPLOY}" for abc1234', str(stopped.exception))

    def test_a_workflow_that_never_finishes_is_left_for_the_next_run(self):
        with self.assertRaises(Stop) as stopped:
            self.workflow(minutes=0)
        self.assertEqual((stopped.exception.code, stopped.exception.summary, str(stopped.exception)),
                         (3, {'retry': True}, f'Timed out waiting for "{update_site.DEPLOY}" on abc1234'))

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
    """publish() and finish_deploy() with the release script, the push, GitHub and the site replaced: nothing is cut or pushed."""

    COUNTS = {'events': 520, 'players': 3500, 'clubs': 191, 'matches': 89663, 'doubles': 3152, 'fixtures': 8888, 'rankings': 339633}

    def publish(self, *, validated=True, cut=done(), push=done(), deployed=True, site=('1.5.1', '1.5.2'), markers=None, accepted=()):
        commands, waited, self.paused = [], [], []
        markers = iter(markers or [None, None])

        def run(command, **kwargs):
            commands.append((command, kwargs.get('env', {}).get('PUBLISH')))
            if command[1:] == [str(update_site.SCRIPTS/'release.py'), 'patch']:
                return cut
            if command[:3] == ['git', 'push', '--atomic'] or command[:3] == ['git', 'push', '--force']:
                return push
            raise AssertionError(f'unexpected command: {command}')  # fail closed

        def workflow(commit, name):
            waited.append(name)
            return validated if name == refresh.VALIDATION else deployed
        with patch.object(update_site.subprocess, 'run', run), patch.object(update_site, 'read_version', lambda root: '1.5.2'), \
                patch.object(refresh, 'git', lambda *command: 'abc1234def'), patch.object(refresh, 'say', lambda text: None), \
                patch.object(update_site, 'wait_for_workflow', workflow), patch.object(update_site, 'live_version', lambda attempts=20: iter(site)), \
                patch.object(update_site, 'live_marker', lambda: next(markers)), patch.object(update_site, 'pause_updates', self.paused.append), \
                patch.object(refresh, 'accepted_changes', lambda path: list(accepted)):
            try:
                return update_site.publish(), commands, waited
            except Stop as stop:
                return stop, commands, waited

    def test_results_are_released_pushed_with_their_tag_and_confirmed_on_the_site(self):
        version, commands, waited = self.publish()
        self.assertEqual(version, '1.5.2')
        self.assertEqual(commands[1], (['git', 'push', '--atomic', 'origin', 'develop', 'develop:main', 'v1.5.2'], '1'),
                         'the guard lets only this push through: develop, main and the tag together, asked for with PUBLISH=1')
        self.assertEqual((len(commands), waited), (2, [refresh.VALIDATION, update_site.DEPLOY]),
                         'nothing is released before GitHub has validated the very commit that is released')

    def test_each_step_that_fails_says_how_far_it_got_and_whether_trying_again_can_help(self):
        stop, commands, _ = self.publish(validated=False)
        self.assertEqual((stop.code, commands), (2, []), 'results that failed validation are not released')
        self.assertIn('"Validate archive" failed for abc1234', str(stop))
        stop, commands, _ = self.publish(cut=done(1, '', 'Not released: origin/main has commits this checkout lacks'))
        self.assertEqual((stop.code, len(commands)), (2, 1), 'nothing is pushed when no release was cut')
        self.assertIn('the release was not cut: Not released: origin/main has commits', str(stop))
        stop, _, _ = self.publish(push=done(1, '', 'Push to main refused by the pre-push guard'))
        self.assertEqual((stop.code, str(stop)), (2, 'Release 1.5.2 was cut, but its push did not go through: Push to main refused by the pre-push guard'))
        stop, _, _ = self.publish(push=done(1, '', 'fatal: unable to access \'https://github.com/x.git/\': Could not resolve host: github.com'))
        self.assertEqual((stop.code, stop.summary), (3, {'retry': True}), 'a push the network refused is tried again by the next run')
        stop, _, _ = self.publish(deployed=False)
        self.assertIn('was pushed, but its deploy failed', str(stop))

    def test_a_release_that_shows_less_on_the_public_site_is_put_back_automatically(self):
        before = {'version': '1.5.1', 'counts': dict(self.COUNTS)}
        after = {'version': '1.5.2', 'counts': {**self.COUNTS, 'matches': 89000}}
        stop, commands, _ = self.publish(markers=[before, after], site=('1.5.2', '1.5.1'))
        self.assertEqual(stop.code, 2)
        self.assertEqual(commands[-1], (['git', 'push', '--force', 'origin', 'v1.5.1^{commit}:main'], '1'), 'the release before it is pushed back')
        self.assertIn('matches fell from 89663 to 89000', str(stop))
        self.assertIn('Release 1.5.1 was put back automatically and the weekly update is paused', str(stop))
        self.assertEqual(len(self.paused), 1)

    def test_a_release_that_only_lost_what_was_accepted_or_a_little_of_the_live_ranking_stays(self):
        before = {'version': '1.5.1', 'counts': dict(self.COUNTS)}
        after = {'version': '1.5.2', 'counts': {**self.COUNTS, 'matches': 89661, 'players': 3490, 'rankings': 339000, 'fixtures': 8900}}
        version, commands, _ = self.publish(markers=[before, after], accepted=['g1', 'g2'])
        self.assertEqual((version, len(commands), self.paused), ('1.5.2', 2, []))
        version, _, _ = self.publish(markers=[None, after])  # a site that could not be read before: nothing to compare
        self.assertEqual(version, '1.5.2')
        version, _, _ = self.publish(markers=[{'version': '1.5.1'}, after])  # a release from before the totals were published
        self.assertEqual(version, '1.5.2')

    def test_the_comparison_of_totals(self):
        before = {'counts': {'events': 10, 'players': 100, 'matches': 50, 'rankings': 1000}}
        self.assertEqual(update_site.shrank(before, {'counts': {'events': 9, 'players': 99, 'matches': 48, 'rankings': 981}}, 2),
                         ['events fell from 10 to 9'])
        self.assertEqual(update_site.shrank(before, {'counts': {'events': 10, 'players': 97, 'matches': 47, 'rankings': 970}}, 2),
                         ['matches fell from 50 to 47', 'players fell from 100 to 97', 'rankings fell from 1000 to 970'])
        self.assertEqual(update_site.shrank(before, {'counts': 'broken'}, 0), [])

    def test_a_site_that_is_slow_to_show_a_finished_deploy_is_not_an_alarm(self):
        version, _, _ = self.publish(site=('1.5.1', None, '1.5.1'))
        self.assertEqual(version, '1.5.2')

    def finish(self, *, live, runs):
        commands = []

        def run(command, **kwargs):
            commands.append(command)
            if command[:3] == ['gh', 'run', 'list']:
                return done(0, json.dumps(runs))
            if command[:3] in (['gh', 'run', 'rerun'], ['gh', 'workflow', 'run']):
                return done()
            raise AssertionError(f'unexpected command: {command}')
        with patch.object(update_site.subprocess, 'run', run), patch.object(update_site, 'read_version', lambda root: '1.5.2'), \
                patch.object(refresh, 'git', lambda *command: 'abc1234def'), patch.object(refresh, 'say', lambda text: None), \
                patch.object(update_site, 'live_version', lambda attempts=20, pause=15: iter([live]) if attempts == 1 else iter(['1.5.2'])), \
                patch.object(update_site, 'live_marker', lambda: None), \
                patch.object(update_site, 'wait_for_workflow', lambda commit, name: True), patch.object(update_site.time, 'sleep', lambda s: None):
            return update_site.finish_deploy(), [command[:3] for command in commands if command[:3] != ['gh', 'run', 'list']]

    def test_a_release_that_never_reached_the_site_is_deployed_again(self):
        run_of = lambda status, conclusion: {'name': update_site.DEPLOY, 'status': status, 'conclusion': conclusion, 'databaseId': 77}  # noqa: E731
        self.assertEqual(self.finish(live='1.5.2', runs=[]), (None, []))            # the site is up to date
        self.assertEqual(self.finish(live=None, runs=[]), (None, []))               # the site cannot be asked right now
        self.assertEqual(self.finish(live='1.5.1', runs=[run_of('completed', 'success')]), (None, []))  # deployed, only slow to show
        note = 'Release 1.5.2 had not reached the public site; it is deployed now.'
        self.assertEqual(self.finish(live='1.5.1', runs=[run_of('completed', 'failure')]), (note, [['gh', 'run', 'rerun']]))
        self.assertEqual(self.finish(live='1.5.1', runs=[]), (note, [['gh', 'workflow', 'run']]), 'a deploy that never started is started')


class RollbackTests(unittest.TestCase):
    """Putting an earlier release back: the update's own step and scripts/rollback.py, with Git and the site replaced."""

    def test_put_back_pushes_the_releases_own_commit_and_waits_until_the_site_shows_it(self):
        pushed = []
        with patch.object(update_site.subprocess, 'run', lambda command, **k: pushed.append((command, k['env'].get('PUBLISH'))) or done()), \
                patch.object(update_site, 'live_version', lambda attempts=20: iter(['1.7.2', None, '1.7.1'])):
            self.assertEqual(update_site.put_back('1.7.1'), '1.7.1')
        self.assertEqual(pushed, [(['git', 'push', '--force', 'origin', 'v1.7.1^{commit}:main'], '1')])
        with patch.object(update_site.subprocess, 'run', lambda command, **k: done(1, '', 'Push to main refused by the pre-push guard')), \
                self.assertRaisesRegex(Stop, 'Release 1.7.1 could not be put back: Push to main refused'):
            update_site.put_back('1.7.1')

    def rollback(self, *arguments, public='1.7.2', tags=('1.7.2', '1.7.1', '1.7.0', '1.6.0')):
        import rollback
        listing = ''.join(f'abc\trefs/tags/v{tag}\n' for tag in tags)+'abc\trefs/tags/v1.7.1^{}\n'
        calls, printed = [], io.StringIO()

        def run(command, **kwargs):
            calls.append(command)
            return done(0, listing) if command[:3] == ['git', 'ls-remote', '--tags'] else done()
        with tempfile.TemporaryDirectory() as tmp, patch.object(rollback.subprocess, 'run', run), \
                patch.object(update_site, 'live_marker', lambda: {'version': public}), \
                patch.object(update_site, 'put_back', lambda version: calls.append(('put back', version)) or version), \
                patch.object(refresh, 'CAPTURE', Path(tmp)), patch.object(sys, 'argv', ['rollback.py', *arguments]), contextlib.redirect_stdout(printed):
            rollback.main()
            paused = (Path(tmp)/update_site.PAUSE).read_text() if (Path(tmp)/update_site.PAUSE).exists() else None
        return printed.getvalue(), calls, paused

    def test_rollback_shows_what_it_can_go_back_to_and_changes_nothing(self):
        said, calls, paused = self.rollback()
        self.assertIn('The public site shows release 1.7.2.', said)
        self.assertIn('Releases it can go back to, newest first: 1.7.1, 1.7.0, 1.6.0', said)
        self.assertEqual(([c for c in calls if c[0] == 'put back'], paused), ([], None))

    def test_rollback_puts_an_older_release_back_and_pauses_the_update(self):
        said, calls, paused = self.rollback('--to', 'v1.7.0')
        self.assertIn(('put back', '1.7.0'), calls)
        self.assertIn('The public site shows release 1.7.0 again. The weekly update is paused.', said)
        self.assertTrue(paused.startswith('Release 1.7.0 was put back by hand, replacing 1.7.2'))
        for arguments, refusal in ((('--to', '1.9.0'), 'There is no release 1.9.0 on GitHub'),
                                   (('--to', '1.7.2'), 'not older than the release the site shows'),
                                   (('--to', 'latest'), 'There is no release latest')):
            with self.subTest(arguments=arguments), self.assertRaisesRegex(SystemExit, refusal):
                self.rollback(*arguments)


class CommandTests(unittest.TestCase):
    """main(): every way a run can end leaves an exit status, a line in the run log, a heartbeat and a printed summary."""

    def run_main(self, outcome, *arguments, earlier=()):
        def update(args):
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        def untouched(*args, **kwargs):  # fail closed: main() itself must reach neither Git nor the source
            raise AssertionError('the update was not replaced')
        notes, alerts, printed, self.reported = [], [], io.StringIO(), []
        with tempfile.TemporaryDirectory() as tmp:
            capture, state = Path(tmp)/'capture', Path(tmp)/'state'
            if earlier:
                capture.mkdir()
                (capture/'update-runs.log').write_text(''.join(json.dumps(entry)+'\n' for entry in earlier))
            with patch.object(update_site, 'update', update), patch.object(refresh, 'CAPTURE', capture), \
                    patch.object(refresh, 'git', untouched), patch.object(refresh, 'run', untouched), \
                    patch.object(refresh, 'say', lambda text: None), patch.object(update_site, 'notify', notes.append), \
                    patch.object(update_site, 'alert', alerts.append), patch.dict(os.environ, {'GREEK_TT_STATE': str(state)}), \
                    patch.object(update_site, 'report_to_github', lambda summary: self.reported.append(summary['status'])), \
                    patch.object(sys, 'argv', ['update_site.py', *arguments]), contextlib.redirect_stdout(printed), \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ended:
                    update_site.main()
            log = capture/'update-runs.log'
            logged = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()][len(earlier):] if log.exists() else []
            self.assertFalse((capture/'update.lock').exists(), 'the lock is released however the run ends')
            self.heartbeat = json.loads((state/'last-run.json').read_text()) if (state/'last-run.json').exists() else None
        self.alerts, self.printed = alerts, printed.getvalue()
        if not logged:
            return ended.exception.code, None, notes
        self.assertEqual(len(logged), 1)
        self.assertRegex(logged[0].pop('at'), r'^\d{4}-\d\d-\d\dT')
        self.assertEqual(json.loads(self.printed), logged[0], 'the printed summary is the logged one')
        return ended.exception.code, logged[0], notes

    def test_a_finished_run_ends_cleanly_with_its_summary_and_a_heartbeat(self):
        code, summary, notes = self.run_main({'status': 'nothing_new', 'as_of': '2026-12-06', 'requests': 102})
        self.assertEqual((code, summary, notes), (0, {'status': 'nothing_new', 'as_of': '2026-12-06', 'requests': 102}, []))
        self.assertEqual(self.heartbeat['status'], 'nothing_new')

    def test_the_outcome_is_shown_as_a_notification_when_asked(self):
        _, summary, notes = self.run_main({'status': 'published', 'version': '1.5.2', 'news': ['12 new singles']}, '--publish', '--notify')
        self.assertEqual((notes, self.alerts), (['Published as v1.5.2: 12 new singles.'], []))

    def test_the_scheduled_run_and_a_publishing_run_report_their_outcome_to_github(self):
        self.run_main(Stop(2, 'Release 1.5.2 was pushed, but its deploy failed'), '--publish', '--notify')
        self.assertEqual(self.reported, ['stopped'])
        self.run_main({'status': 'published', 'version': '1.5.2'}, '--publish')
        self.assertEqual(self.reported, ['published'], 'a run by hand that publishes stands in for the scheduled one')
        self.run_main({'status': 'staged', 'commit': 'abc1234'})
        self.assertEqual(self.reported, [], 'a trial run that does not publish reports nothing')

    def test_what_needs_a_person_keeps_what_was_done_before_it_and_stays_on_the_screen(self):
        told = '1 competition(s) could not be checked and stay as archived: 874 (the source did not answer).'
        stop = Stop(2, told, {'status': 'published', 'version': '1.5.9', 'commit': 'abc1234', 'as_of': '2026-12-06', 'attention': [told]})  # noqa: E501
        code, summary, notes = self.run_main(stop, '--publish', '--notify')
        self.assertEqual(code, 2)
        self.assertEqual(summary, {'status': 'stopped', 'done': 'published', 'version': '1.5.9', 'commit': 'abc1234', 'as_of': '2026-12-06',
                                   'attention': [told], 'reason': told})
        self.assertEqual(notes, ['Please look (v1.5.9 was published first): '+told])
        self.assertEqual(self.alerts, notes, 'a dialog that stays until it is dismissed, besides the notification')

    def test_a_run_that_could_not_start_one_that_can_be_tried_again_and_one_that_failed_are_told_apart(self):
        code, summary, _ = self.run_main(Stop(3, 'Publishing runs from the checkout of develop; this one is on main'), '--notify')
        self.assertEqual((code, summary['status'], summary['done'], len(self.alerts)), (3, 'not_run', None, 1))
        code, summary, notes = self.run_main(Stop(3, 'GitHub could not be reached for 10 minutes', {'retry': True}), '--notify')
        self.assertEqual((code, summary['status'], summary['retry'], self.alerts), (3, 'not_run', True, []), 'no dialog: the next run tries again')
        self.assertIn('It will be tried again on the next run.', notes[0])
        code, summary, _ = self.run_main(DataError('git fetch --tags origin develop main failed: fatal: unable to access'))
        self.assertEqual((code, summary['status'], summary['retry']), (3, 'not_run', True))
        code, summary, _ = self.run_main(OSError('disk full'), '--notify')
        self.assertEqual((code, summary, len(self.alerts)), (3, {'status': 'failed', 'reason': 'OSError: disk full'}, 1))

    def test_a_weekly_job_does_nothing_once_the_week_has_its_run_and_tries_again_after_a_failure(self):
        now = dt.datetime.now().astimezone()
        monday = (now-dt.timedelta(days=now.weekday())).replace(hour=0, minute=1, second=0, microsecond=0)
        ran = {'at': monday.isoformat(timespec='seconds'), 'status': 'published'}
        code, summary, _ = self.run_main({'status': 'nothing_new'}, '--weekly', '1', earlier=[ran])
        self.assertEqual((code, summary, self.heartbeat), (0, None, None), 'no cycle, no log line, no heartbeat')
        self.assertIn("This week's update has already run", self.printed)
        failed = {'at': monday.isoformat(timespec='seconds'), 'status': 'not_run'}
        code, summary, _ = self.run_main({'status': 'nothing_new'}, '--weekly', '1', earlier=[failed])
        self.assertEqual((code, summary), (0, {'status': 'nothing_new'}))

    def test_the_source_pages_are_backed_up_after_a_run_and_a_failed_backup_never_changes_its_outcome(self):
        calls = []
        failure = 'The backup of the source pages failed; the next daily start tries again: disk full'
        with patch.object(update_site, 'back_up', lambda: calls.append('backup') or failure):
            code, summary, notes = self.run_main({'status': 'nothing_new'}, '--notify')
        self.assertEqual((code, summary, calls), (0, {'status': 'nothing_new'}, ['backup']))
        self.assertEqual(notes, [f'Nothing new at the source. Nothing was changed. Note: {failure}'])
        # A start after the week's run makes the backup that failed, and says so when it fails again.
        now = dt.datetime.now().astimezone()
        ran = {'at': (now-dt.timedelta(days=now.weekday())).replace(hour=0, minute=1).isoformat(timespec='seconds'), 'status': 'published'}
        with patch.object(update_site, 'back_up', lambda: calls.append('backup') or failure):
            code, summary, notes = self.run_main({'status': 'nothing_new'}, '--weekly', '1', '--notify', earlier=[ran])
        self.assertEqual((code, summary, calls[-1], notes), (0, None, 'backup', [failure]))
        self.assertIn(failure, self.printed)

    def test_a_backup_reports_what_it_did_and_turns_any_error_into_a_note(self):
        import backup_capture
        printed = io.StringIO()
        with patch.object(backup_capture, 'when_due', lambda capture, state: 'Backed up the source pages to /backups: 2 archives.'), \
                contextlib.redirect_stdout(printed):
            self.assertIsNone(update_site.back_up())
        self.assertEqual(printed.getvalue(), 'Backed up the source pages to /backups: 2 archives.\n')

        def broken(capture, state):
            raise PermissionError('Operation not permitted')
        with patch.object(backup_capture, 'when_due', broken):
            self.assertEqual(update_site.back_up(), 'The backup of the source pages failed; the next daily start tries again: Operation not permitted')

    def test_a_paused_scheduled_run_does_nothing_and_a_run_by_hand_is_not_held_back(self):
        def paused(*arguments):
            with tempfile.TemporaryDirectory() as tmp:
                capture, state = Path(tmp)/'capture', Path(tmp)/'state'
                capture.mkdir()
                (capture/update_site.PAUSE).write_text('Paused by hand\n')
                ran, printed = [], io.StringIO()
                with patch.object(update_site, 'update', lambda args: ran.append(args) or {'status': 'nothing_new'}), \
                        patch.object(refresh, 'CAPTURE', capture), patch.dict(os.environ, {'GREEK_TT_STATE': str(state)}), \
                        patch.object(update_site, 'notify', lambda text: None), patch.object(update_site, 'stay_awake', lambda: None), \
                        patch.object(update_site, 'report_to_github', lambda summary: None), \
                        patch.object(sys, 'argv', ['update_site.py', *arguments]), contextlib.redirect_stdout(printed), self.assertRaises(SystemExit) as ended:
                    update_site.main()
                logged = [json.loads(line) for line in (capture/'update-runs.log').read_text().splitlines()]
                return ended.exception.code, ran, logged, printed.getvalue(), (state/'last-ok').exists()
        code, ran, logged, said, alive = paused('--publish', '--notify', '--weekly', '1')
        self.assertEqual((code, ran, [entry['status'] for entry in logged], alive), (0, [], ['paused'], False),
                         'no update, one line in the log, and no sign of life for the watchdog')
        self.assertIn('The weekly update is paused', said)
        self.assertEqual(update_site.describe(logged[0]), 'Paused: the weekly update did nothing.')
        code, ran, logged, said, alive = paused('--publish')
        self.assertEqual((code, len(ran), logged[-1]['status']), (0, 1, 'nothing_new'), 'a person running it by hand decides')

    def test_a_cutoff_that_is_no_date_is_refused(self):
        code, summary, _ = self.run_main({'status': 'nothing_new'}, '--as-of', '../elsewhere')
        self.assertEqual((code, summary), (2, None))

    def test_newer_scripts_restart_the_run_with_the_same_options_marked_as_restarted(self):
        class Replaced(Exception):
            """Stands for the process being replaced: the real call never returns."""

        def execve(program, arguments, environment):
            raise Replaced(program, arguments, environment.get(update_site.RESTARTED))
        with tempfile.TemporaryDirectory() as tmp:
            def restart(args):
                raise update_site.Restart
            # Everything a run that went wrong after all could reach is stubbed: the heartbeat, the desktop and GitHub.
            with patch.object(update_site, 'update', restart), patch.object(refresh, 'CAPTURE', Path(tmp)), \
                    patch.object(refresh, 'say', lambda text: None), patch.object(update_site.os, 'execve', execve), \
                    patch.dict(os.environ, {'GREEK_TT_STATE': str(Path(tmp)/'state')}), patch.object(update_site, 'notify', lambda text: None), \
                    patch.object(update_site, 'alert', lambda text: None), patch.object(update_site, 'report_to_github', lambda summary: None), \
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
