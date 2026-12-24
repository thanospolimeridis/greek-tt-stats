"""The weekly update recovers by itself from what goes wrong: end to end, offline, in a throwaway copy of the project.

Each scenario runs two weekly updates with the project's own scripts as the scheduled job runs
them: the first with a fault, the second with none. The second must put everything right and
publish. Real here: update_site.py and everything it starts (the refresh cycle, the collector,
the audit and replay, the promotion, the league tables, the release script), Git, the publish
guard, and a local bare repository standing in for GitHub. Stand-ins: the source (a synthetic
one, read from the cycle's cache; every network connection is refused), the gh and node
commands, the site rebuild and the unit tests inside the cycle, the ranking step and the public
site's version and totals.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

TESTS = Path(__file__).resolve().parent
PROJECT = TESTS.parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(PROJECT/'scripts'))
import test_refresh as T  # noqa: E402
from ttscore import Client, Importer  # noqa: E402

QUIET = ['-c', 'commit.gpgsign=false', '-c', 'tag.gpgSign=false']
FIRST = [(1, 'Club A - Club A', 1, 0, 0, 3), (2, 'Club B - Club B', 0, 1, 0, 1)]
SECOND = [(1, 'Club A - Club A', 1, 1, 0, 4), (2, 'Club B - Club B', 1, 1, 0, 4)]
THIRD = [(1, 'Club A - Club A', 2, 1, 0, 7), (2, 'Club B - Club B', 1, 2, 0, 5)]
# When the synthetic source answered. Later cycles must read their pages after the cycle started (the audit lets a
# response be replaced only by one retrieved during the cycle), and a cycle starts on the real clock.
WHEN = {'2026-11-20': '2026-11-20T07:00:00+00:00', '2026-11-27': '2099-01-01T07:00:00+00:00', '2026-12-04': '2099-01-08T07:00:00+00:00'}

GH = r'''#!/bin/bash
# Stands in for gh: "gh run list" answers from control/gh_mode; anything else succeeds.
C="$(cd "$(dirname "$0")/../control" && pwd)"
[ "$1 $2" = "run list" ] || exit 0
V='Validate archive'; D='Validate and publish static archive'
case "$(cat "$C/gh_mode" 2>/dev/null || echo ok)" in
  ok)      echo "[{\"databaseId\":1,\"name\":\"$V\",\"status\":\"completed\",\"conclusion\":\"success\"},{\"databaseId\":2,\"name\":\"$D\",\"status\":\"completed\",\"conclusion\":\"success\"}]";;
  pending) echo "[{\"databaseId\":1,\"name\":\"$V\",\"status\":\"in_progress\",\"conclusion\":\"\"}]";;
  signed_out) echo 'To get started with GitHub CLI, please run:  gh auth login' >&2; exit 4;;
esac
'''
PRE_RECEIVE = r'''#!/bin/bash
# "The push did not get through": control/reject_push holds "all" or "main". Hooks of a bare repository run in it.
mode="$(cat ../control/reject_push 2>/dev/null || true)"
refs="$(cat)"
[ "$mode" = all ] && { echo "push refused (stand-in for a failed push)" >&2; exit 1; }
[ "$mode" = main ] && echo "$refs" | grep -q ' refs/heads/main$' && { echo "push to main refused (stand-in)" >&2; exit 1; }
exit 0
'''
NO_NETWORK = '''
import socket
def _refused(*args, **kwargs):
    raise OSError('network refused in the recovery tests')
socket.create_connection = _refused
socket.getaddrinfo = _refused
'''
# One scheduled run with the stand-ins in place; started as its own process, as launchd starts it.
DRIVER = r'''
import json, os, subprocess, sys, time
from pathlib import Path
S = Path(os.environ['RECOVERY_ROOT'])
fault = os.environ.get('RECOVERY_FAULT', '')
sys.path.insert(0, str(S/'work'/'scripts'))
import refresh, update_site
assert refresh.ROOT == S/'work' and refresh.CAPTURE == S/'capture', (refresh.ROOT, refresh.CAPTURE)
refresh.REMOTE = str(S/'origin.git')
skipped = [0.0]
real_monotonic = time.monotonic
time.sleep = lambda seconds: skipped.__setitem__(0, skipped[0]+seconds)
time.monotonic = lambda: real_monotonic()+skipped[0]
real_script = refresh.Cycle.run
def script(self, *command):
    if Path(str(command[0])).name in ('check_reproducible_build.py', '-m'):
        return ''  # the site rebuild and the unit tests pass
    return real_script(self, *command)
refresh.Cycle.run = script
refresh.refresh_rankings = lambda cycle, offline=False, check=False: {'snapshots_added': 0, 'rejected': 0, 'rejected_snapshots': [], 'updated': []}
if fault == 'kill-after-push':
    real_run = refresh.subprocess.run
    def dying(command, *args, **kwargs):
        if list(command[:3]) == ['gh', 'run', 'list']:
            raise KeyboardInterrupt('killed while waiting for GitHub, after the push')
        return real_run(command, *args, **kwargs)
    refresh.subprocess.run = dying
if fault.startswith('push-race'):
    # Another session pushes to develop just before the run pushes its results: a feature, or a change to the same data.
    real_git = refresh.git
    def racing(*args, **kwargs):
        if args[:3] == ('push', 'origin', 'HEAD:develop') and not (S/'other').exists():
            other = S/'other'
            subprocess.run(['git', 'clone', '-q', '-b', 'develop', str(S/'origin.git'), str(other)], check=True, capture_output=True)
            name = 'imports/fixtures.csv' if fault == 'push-race-data' else 'notes.md'
            with open(other/name, 'a', encoding='utf-8') as changed:
                changed.write('from another session\n')
            for step in (['add', '-A'], ['-c', 'user.name=Other', '-c', 'user.email=other@example.invalid', 'commit', '-q', '-m', 'Work from another session'],
                         ['push', '-q', 'origin', 'develop']):
                subprocess.run(['git', *step], cwd=other, check=True, capture_output=True)
        return real_git(*args, **kwargs)
    refresh.git = racing
if fault == 'lose-a-result':
    # A mistake in the promotion that its own audit does not see: a singles match that is already public is gone from imports/.
    real_release = refresh.release
    def losing(cycle):
        summary, table = real_release(cycle), refresh.ROOT/'imports'/'matches.csv'
        public = subprocess.run(['git', 'show', 'v1.0.0:imports/matches.csv'], cwd=S/'work', text=True, capture_output=True, check=True).stdout
        gone = min(line.split(',')[0] for line in public.splitlines()[1:])
        kept = [line for line in table.read_text(encoding='utf-8').splitlines(True) if line.split(',')[0] != gone]
        table.write_text(''.join(kept), encoding='utf-8')
        return summary
    refresh.release = losing
def shown():
    deployed = (S/'control'/'gh_mode').read_text().strip() == 'ok'
    return subprocess.run(['git', 'show', 'origin/main:VERSION'], cwd=S/'work', text=True, capture_output=True).stdout.strip() if deployed else 'older'
def marker():
    # The site's totals, per release shown, from control/counts.json when a scenario sets them.
    version, counts = shown(), S/'control'/'counts.json'
    totals = json.loads(counts.read_text()).get(version) if counts.exists() else None
    return {'version': version, **({'counts': totals} if totals else {})}
update_site.live_marker = marker
def live_version(attempts=20, pause=15):
    for _ in range(attempts):
        yield shown()
update_site.live_version = live_version
real_execve = os.execve
def restart(program, arguments, environment):
    real_execve(sys.executable, [sys.executable, __file__, *arguments[2:]], environment)
update_site.os.execve = restart
update_site.main()
'''


def git(cwd, *args, env=None):
    return subprocess.run(['git', *QUIET, *args], cwd=cwd, check=True, text=True, capture_output=True, env=env).stdout.strip()


class Project:
    """A throwaway copy of the project with a synthetic archive released as v1.0.0, and its own 'GitHub'."""

    def __init__(self, root):
        self.root = root = Path(root).resolve()  # /var and /private/var are one folder on macOS; the scripts resolve their paths
        self.work, self.origin, self.capture, self.control = root/'work', root/'origin.git', root/'capture', root/'control'

    @classmethod
    def build(cls, root):
        project = cls(root)
        root = project.root
        for folder in (project.control, root/'bin', root/'guard', project.capture):
            folder.mkdir(parents=True)
        (root/'bin'/'gh').write_text(GH)
        (root/'bin'/'node').write_text('#!/bin/bash\nexit 0\n')
        (root/'bin'/'osascript').write_text('#!/bin/bash\nexit 0\n')
        for tool in (root/'bin').iterdir():
            tool.chmod(0o755)
        (root/'guard'/'sitecustomize.py').write_text(NO_NETWORK)
        (root/'driver.py').write_text(DRIVER)
        (project.control/'gh_mode').write_text('ok\n')
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(project.origin)], check=True)
        hook = project.origin/'hooks'/'pre-receive'
        hook.write_text(PRE_RECEIVE)
        hook.chmod(0o755)
        work = project.work
        shutil.copytree(PROJECT/'scripts', work/'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        (work/'data').mkdir()
        for name in ('verified_events.json', 'identity-corrections.json', 'accepted-source-changes.json'):
            if (PROJECT/'data'/name).exists():
                shutil.copyfile(PROJECT/'data'/name, work/'data'/name)
        (work/'README.md').write_text('# Test\n\n## Current coverage\n\nold\n\n## Use and build\n\nrest\n')
        (work/'VERSION').write_text('1.0.0\n')
        (work/'CHANGELOG.md').write_text('# Changelog\n')
        (work/'.gitignore').write_text('__pycache__/\n*.pyc\n*.tmp\n')
        subprocess.run(['git', 'init', '-q', '-b', 'develop', str(work)], check=True)
        for key, value in (('user.name', 'Recovery'), ('user.email', 'recovery@example.invalid')):
            git(work, 'config', key, value)
        shutil.copyfile(work/'scripts'/'hooks'/'pre-push', work/'.git'/'hooks'/'pre-push')
        (work/'.git'/'hooks'/'pre-push').chmod(0o755)
        git(work, 'remote', 'add', 'origin', str(project.origin))
        project.python(textwrap.dedent('''
            import contextlib, io, json, os, sys
            from pathlib import Path
            sys.path.insert(0, os.environ['PROJECT_TESTS']); sys.path.insert(0, os.path.join(os.environ['RECOVERY_ROOT'], 'work', 'scripts'))
            import refresh, test_refresh as T
            from batch_import import atomic_json
            from ttscore import Client, Importer
            cycle = refresh.Cycle('2026-11-20', clock=lambda: '2026-11-20T06:00:00+00:00')
            source = T.Source(cycle.cache, '2026-11-20T07:00:00+00:00')
            table = [(1, 'Club A - Club A', 1, 0, 0, 3), (2, 'Club B - Club B', 0, 1, 0, 1)]
            source.league('1', '77', [('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-0')], table, {'101': ('1001', True)})
            source.league('2', '88', [('201', '26-01-10', '1-0')], table, {'201': ('2001', True)})
            listing = Importer(Client(cycle.cache, offline=True)); listing.catalog()
            with contextlib.redirect_stdout(io.StringIO()):
                listing.export(refresh.ROOT/'imports')
            plan = refresh.prepare(cycle, offline=True)
            refresh.collect(cycle, plan, offline=True)
            refresh.release(cycle)
            refresh.refresh_standings(cycle, plan)
            atomic_json(cycle.note, {**json.loads(cycle.note.read_text()), 'staged': 'initial'})
            refresh.tidy(cycle)
        '''))
        git(work, 'add', '-A')
        git(work, 'commit', '-q', '-m', 'Synthetic archive checked through 2026-11-20')
        git(work, 'tag', '-a', 'v1.0.0', '-m', 'Release 1.0.0')
        git(work, 'push', '-q', '--atomic', 'origin', 'develop', 'develop:main', 'v1.0.0', env={**os.environ, 'PUBLISH': '1'})
        return project

    def copy(self, root):
        """An independent copy, with the clone pointed at its own 'GitHub'."""
        shutil.copytree(self.root, root, symlinks=True)
        project = Project(root)
        git(project.work, 'remote', 'set-url', 'origin', str(project.origin))
        return project

    def environment(self, **extra):
        return {**os.environ, 'PATH': f"{self.root/'bin'}{os.pathsep}{os.environ['PATH']}", 'PYTHONPATH': str(self.root/'guard'),
                'GREEK_TT_CAPTURE': str(self.capture), 'GREEK_TT_STATE': str(self.root/'state'), 'RECOVERY_ROOT': str(self.root),
                'PROJECT_TESTS': str(TESTS), 'GREEK_TT_UPDATE_RESTARTED': '', **extra}

    def python(self, code):
        done = subprocess.run([sys.executable, '-c', code], cwd=self.work, text=True, capture_output=True, env=self.environment())
        if done.returncode:
            raise AssertionError(done.stdout+done.stderr)

    def week(self, as_of, fixtures, table, sheets, *, extra_listing=None):
        """The source as it shows on the day after as_of, in that cycle's cache."""
        cache = self.capture/'refresh'/as_of/'cache'
        source = T.Source(cache, WHEN[as_of])
        source.league('1', '77', fixtures, table, sheets)
        if extra_listing:
            everything = [e for _, events in source.listing.values() for e in events]+[extra_listing]
            source.put('/customer_events.php', T.grid(*everything), {'customer': '24', 'season': '', 'getStats': '1'})

    def week2(self, **options):
        self.week('2026-11-27', [('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-1')], SECOND, {'102': ('1002', False)}, **options)

    def week3(self, also_102=False):
        sheets = {'103': ('1003', True), **({'102': ('1002', False)} if also_102 else {})}
        self.week('2026-12-04', [('101', '26-11-14', '1-0'), ('102', '26-11-21', '0-1'), ('103', '26-11-28', '1-0')], THIRD, sheets)

    def run(self, as_of, *, fault='', reject='', gh='ok', weekly=False):
        (self.control/'reject_push').write_text(reject)
        (self.control/'gh_mode').write_text(gh+'\n')
        scheduled = ['--weekly', '1'] if weekly else []  # as launchd starts it
        done = subprocess.run([sys.executable, str(self.root/'driver.py'), '--as-of', as_of, '--publish', *scheduled], cwd=self.work, text=True,
                              capture_output=True, env=self.environment(RECOVERY_FAULT=fault))
        said = done.stdout+done.stderr
        if done.returncode:
            # What the cycle's steps printed, so that a failure on another machine (CI) can be read from its message.
            folder = self.capture/'refresh'/as_of
            said += f"\n--- {folder.name}: {sorted(p.name for p in folder.iterdir()) if folder.exists() else 'no folder'}"
            for path in (folder/'refresh.log', folder/'state.json', folder/'cycle.json', self.work/'data'/'import-plan.json'):
                if path.exists():
                    said += f'\n--- {path.name}:\n'+path.read_text(encoding='utf-8', errors='replace')[-6000:]
        return done.returncode, said

    def state(self):
        remote = lambda *args: git(self.origin, *args)  # noqa: E731
        published = len(T.rows(self.work/'imports', 'fixtures'))
        cycles = {}
        for folder in sorted((self.capture/'refresh').glob('*')):
            note = folder/'cycle.json'
            cycles[folder.name] = __import__('json').loads(note.read_text()).get('staged') if note.exists() else None
        return {'main': remote('show', 'main:VERSION'), 'unreleased': int(remote('rev-list', '--count', 'main..develop')),
                'ahead': int(git(self.work, 'rev-list', '--count', 'origin/develop..develop')), 'tree': git(self.work, 'status', '--porcelain'),
                'fixtures': published, 'cycles': cycles,
                'checked_through': __import__('json').loads((self.work/'imports'/'provenance.json').read_text())['coverage']['batch']['as_of']}


@unittest.skipUnless(shutil.which('git') and sys.platform != 'win32', 'needs git and a POSIX shell')
class RecoveryTests(unittest.TestCase):
    """A fault in week 2, then a clean week 3: the second run must leave the site complete and nothing waiting."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Project.build(Path(cls.tmp.name)/'base')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = self.base.copy(Path(folder.name)/'project')

    def recovered(self, said):
        state = self.project.state()
        self.assertEqual((state['main'], state['unreleased'], state['ahead'], state['tree'], state['fixtures'], state['checked_through']),
                         (state['main'], 0, 0, '', 4, '2026-12-04'), said)
        self.assertNotEqual(state['main'], '1.0.0', said)
        self.assertTrue(all(staged for staged in state['cycles'].values()), (state['cycles'], said))
        return state

    def test_two_clean_weeks_are_each_published(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27')
        self.assertEqual((code, self.project.state()['main']), (0, '1.0.1'), said)
        self.project.week3()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertEqual(self.recovered(said)['main'], '1.0.2')

    def test_a_staging_push_that_failed_is_pushed_and_published_and_its_evidence_kept(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', reject='all')
        self.assertEqual((code, self.project.state()['ahead']), (2, 1), said)
        self.project.week3()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertIn('whose results an earlier run had committed, was marked finished; its evidence is kept', said)
        self.assertIn('could not push are on develop now', said)
        self.recovered(said)
        self.assertTrue((self.project.capture/'refresh'/'2026-11-27'/'cache').exists())

    def test_a_release_that_could_not_be_pushed_is_cut_again(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', reject='main')
        self.assertEqual((code, self.project.state()['unreleased']), (2, 1), said)
        self.project.week3()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertIn('Release 1.0.1, which an earlier run cut and could not push, was dropped', said)
        self.assertEqual(self.recovered(said)['main'], '1.0.1')

    def test_a_check_github_never_finished_is_published_by_the_next_run(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', gh='pending')
        self.assertEqual((code, self.project.state()['unreleased'], self.project.state()['main']), (3, 1, '1.0.0'), said)
        self.assertIn('Not run: Timed out waiting for "Validate archive"', said)
        self.project.week3()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.recovered(said)

    def test_a_run_killed_after_its_push_is_finished_by_the_next_run(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', fault='kill-after-push')
        self.assertNotEqual(code, 0, said)
        self.assertEqual(self.project.state()['cycles']['2026-11-27'], None, 'the cycle was cut short')
        self.project.week3()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertIn('whose results an earlier run had committed, was marked finished', said)
        self.recovered(said)

    def test_a_bad_page_cached_in_a_cycle_is_read_again_by_the_next_run(self):
        self.project.week2(extra_listing=('3', 'Just Added', '12/12/26-13/12/26'))
        code, said = self.project.run('2026-11-27')
        self.assertEqual(code, 2, said)
        self.assertIn('All-seasons listing disagrees with union of season listings', said)
        self.project.week3(also_102=True)
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertIn('which an earlier run did not finish, was dropped; this run reads everything again', said)
        state = self.recovered(said)
        self.assertNotIn('2026-11-27', state['cycles'])

    def test_a_cycle_that_would_lose_a_published_result_is_stopped_and_the_next_run_publishes_everything(self):
        published = T.rows(self.project.work/'imports', 'matches')
        develop = git(self.project.origin, 'rev-parse', 'develop')
        self.project.week2()
        code, said = self.project.run('2026-11-27', fault='lose-a-result')
        self.assertEqual(code, 2, said)
        self.assertIn('The refresh through 2026-11-27 stopped: The refreshed archive would lose or change what a release published: '
                      f'matches: {min(published)} was removed; nothing was staged', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['ahead'], state['cycles']['2026-11-27']), ('1.0.0', 0, None), 'nothing committed here')
        self.assertEqual(git(self.project.origin, 'rev-parse', 'develop'), develop, 'nothing pushed')
        self.project.week3(also_102=True)
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertIn('which an earlier run did not finish, was dropped; this run reads everything again', said)
        self.recovered(said)
        now = T.rows(self.project.work/'imports', 'matches')
        self.assertEqual({ident: now.get(ident) for ident in published}, published, 'every result published before is there, unchanged')

    def test_a_release_that_shows_less_is_put_back_and_nothing_is_published_until_a_person_releases(self):
        paused = self.project.capture/'pause-update'
        (self.project.control/'counts.json').write_text('{"1.0.0": {"matches": 300, "fixtures": 3}, "1.0.1": {"matches": 3, "fixtures": 3}}')
        self.project.week2()
        code, said = self.project.run('2026-11-27')
        self.assertEqual(code, 2, said)
        self.assertIn('Release 1.0.1 showed less than 1.0.0 on the public site (matches fell from 300 to 3). '
                      'Release 1.0.0 was put back automatically and the weekly update is paused', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['unreleased'], state['ahead'], state['tree']), ('1.0.0', 2, 0, ''),
                         'main is back on 1.0.0 (pushed through the real guard); release 1.0.1 waits on develop')
        self.assertIn('v1.0.1', git(self.project.origin, 'tag', '--list'))
        self.assertTrue(paused.read_text().startswith('Release 1.0.1 was put back to 1.0.0 because matches fell from 300 to 3'))
        # While it is paused, the scheduled start does nothing at all.
        self.project.week3()
        code, said = self.project.run('2026-12-04', weekly=True)
        self.assertEqual(code, 0, said)
        self.assertIn('The weekly update is paused', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['checked_through'], state['cycles']['2026-12-04']), ('1.0.0', '2026-11-27', None))
        # Resumed (schedule_update.py resume) with the cause fixed: new results are staged, and the release a
        # person has not approved again keeps them from the site.
        paused.unlink()
        (self.project.control/'counts.json').unlink()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 0, said)
        self.assertIn('Staged, not published: develop also holds 1 unreleased commit(s)', said)
        self.assertIn('"Release 1.0.1"', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['checked_through'], state['tree'], state['ahead']), ('1.0.0', '2026-12-04', '', 0))

    def test_a_signed_out_gh_is_told_at_once_and_the_next_run_publishes(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', gh='signed_out')
        self.assertEqual(code, 2, said)
        self.assertIn('The GitHub command line (gh) failed: To get started with GitHub CLI, please run:  gh auth login', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['unreleased'], state['ahead']), ('1.0.0', 1, 0), 'the results are on develop, waiting')
        self.project.week3()
        code, said = self.project.run('2026-12-04')  # gh signed in again
        self.assertEqual(code, 0, said)
        self.recovered(said)

    def test_a_feature_pushed_while_the_cycle_ran_is_placed_under_the_results_in_the_same_run(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', fault='push-race')
        self.assertEqual(code, 0, said)
        self.assertIn('develop moved on GitHub while the cycle ran; the results are placed on top of the newer work', said)
        self.assertIn('Staged, not published: develop also holds 1 unreleased commit(s)', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['unreleased'], state['ahead'], state['tree'], state['checked_through']),
                         ('1.0.0', 2, 0, '', '2026-11-27'), 'pushed in the same run; the results wait with the feature, as always')
        self.assertTrue(state['cycles']['2026-11-27'], said)

    def test_results_made_from_data_another_session_changed_meanwhile_wait_for_a_person(self):
        self.project.week2()
        code, said = self.project.run('2026-11-27', fault='push-race-data')
        self.assertEqual(code, 2, said)
        self.assertIn('changed data the results change too, first imports/fixtures.csv; the results are committed here, unpushed', said)
        self.assertEqual(self.project.state()['ahead'], 1, said)
        self.project.week3()
        code, said = self.project.run('2026-12-04')
        self.assertEqual(code, 2, said)
        self.assertIn('change data that newer work on develop changed too, first imports/fixtures.csv', said)
        state = self.project.state()
        self.assertEqual((state['main'], state['ahead'], state['tree']), ('1.0.0', 1, ''), 'nothing pushed, nothing dropped, nothing half done')
        self.assertTrue(git(self.project.work, 'log', '-1', '--format=%s').startswith('Refresh results through 2026-11-27'))


if __name__ == '__main__':
    unittest.main()
