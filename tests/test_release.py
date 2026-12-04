import contextlib
import datetime as dt
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import release
from build import read_version
from release import ReleaseError, bump, cut, released, with_section

DAY = dt.date(2026, 11, 21)


def git(root, *args, env=None):
    return subprocess.run(['git', *args], cwd=root, capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


def repository(folder, version='1.0.0'):
    """A develop checkout holding VERSION, immune to the machine's own Git settings."""
    root = Path(folder)/'work'
    root.mkdir()
    git(root, 'init', '--quiet', '--initial-branch', 'develop')
    for key, value in (('user.name', 'Test'), ('user.email', 'test@example.invalid'),
                       ('commit.gpgsign', 'false'), ('tag.gpgsign', 'false'),
                       ('core.hooksPath', str(root/'.git'/'hooks'))):
        git(root, 'config', key, value)
    commit(root, 'VERSION', version+'\n', 'Start the archive')
    return root


def commit(root, name, text, subject):
    (root/name).write_text(text, encoding='utf-8')
    git(root, 'add', name)
    assert git(root, 'commit', '--quiet', '-m', subject).returncode == 0


class VersionTests(unittest.TestCase):
    def test_the_project_version_is_well_formed(self):
        self.assertRegex(read_version(ROOT), r'^\d+\.\d+\.\d+$')

    def test_bump_resets_the_lower_parts(self):
        self.assertEqual([bump('1.4.2', part) for part in ('major', 'minor', 'patch')], ['2.0.0', '1.5.0', '1.4.3'])
        self.assertEqual(bump('1.9.9', 'minor'), '1.10.0')

    def test_malformed_version_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            for text in ('1.2', 'v1.2.3', '1.02.3', ''):
                (Path(tmp)/'VERSION').write_text(text)
                with self.assertRaises(SystemExit):
                    read_version(Path(tmp))
            (Path(tmp)/'VERSION').unlink()
            self.assertIsNone(read_version(Path(tmp)))

    def test_new_section_goes_above_earlier_releases(self):
        first = with_section('', '1.0.0', '2026-11-21', ['First versioned release.'])
        self.assertTrue(first.startswith('# Changelog\n'))
        second = with_section(first, '1.1.0', '2026-11-22', ['Add a thing', 'Fix a thing'])
        self.assertIn('\n\n## 1.1.0 — 2026-11-22\n\n- Add a thing\n- Fix a thing\n\n## 1.0.0 — 2026-11-21\n\n- First versioned release.\n', second)
        self.assertEqual(second.count('# Changelog'), 1)


class CutTests(unittest.TestCase):
    def test_release_writes_version_changelog_commit_and_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            with self.assertRaisesRegex(ReleaseError, 'never released'):
                cut(root, 'patch', DAY)
            self.assertEqual(cut(root, '1.0.0', DAY), '1.0.0')
            self.assertIn('## 1.0.0 — 2026-11-21\n\n- First versioned release.\n', (root/'CHANGELOG.md').read_text())
            with self.assertRaisesRegex(ReleaseError, 'nothing to release'):
                cut(root, 'patch', DAY)
            commit(root, 'page.txt', 'a', 'Add league standings')
            commit(root, 'page.txt', 'b', 'Stop the page scrolling sideways')
            self.assertEqual(cut(root, 'minor', DAY), '1.1.0')
            self.assertEqual((root/'VERSION').read_text(), '1.1.0\n')
            self.assertEqual(released(root), ['1.0.0', '1.1.0'])
            log = (root/'CHANGELOG.md').read_text()
            self.assertIn('## 1.1.0 — 2026-11-21\n\n- Add league standings\n- Stop the page scrolling sideways\n\n## 1.0.0', log)
            self.assertNotIn('Release 1.0.0', log)
            head = git(root, 'rev-parse', 'HEAD').stdout
            self.assertEqual(git(root, 'rev-parse', 'v1.1.0^{commit}').stdout, head)
            self.assertEqual(git(root, 'log', '-1', '--format=%s').stdout.strip(), 'Release 1.1.0')
            self.assertEqual(git(root, 'status', '--porcelain').stdout, '')

    def test_release_is_refused_when_it_could_not_be_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            cut(root, '1.0.0', DAY)
            commit(root, 'page.txt', 'a', 'Add a page')
            for target, reason in (('1.0.0', 'does not come after'), ('0.9.0', 'does not come after'), ('next', 'Expected major')):
                with self.assertRaisesRegex(ReleaseError, reason):
                    cut(root, target, DAY)
            (root/'page.txt').write_text('unsaved')
            with self.assertRaisesRegex(ReleaseError, 'uncommitted'):
                cut(root, 'patch', DAY)
            git(root, 'checkout', '--quiet', '--', 'page.txt')
            git(root, 'checkout', '--quiet', '-b', 'feature')
            with self.assertRaisesRegex(ReleaseError, 'cut on develop'):
                cut(root, 'patch', DAY)
            self.assertEqual((root/'VERSION').read_text(), '1.0.0\n')
            self.assertEqual(released(root), ['1.0.0'])

    def test_release_waits_for_work_already_on_the_remote(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            git(tmp, 'init', '--quiet', '--bare', 'remote.git')
            git(root, 'remote', 'add', 'origin', str(Path(tmp)/'remote.git'))
            commit(root, 'page.txt', 'a', 'Work another session pushed')
            git(root, 'push', '--quiet', 'origin', 'develop')
            git(root, 'reset', '--quiet', '--hard', 'HEAD~1')
            with self.assertRaisesRegex(ReleaseError, 'origin/develop has commits'):
                cut(root, '1.0.0', DAY)


    def test_counting_up_needs_a_version_to_count_from(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            git(root, 'rm', '--quiet', 'VERSION')
            git(root, 'commit', '--quiet', '-m', 'Drop the version file')
            with self.assertRaisesRegex(ReleaseError, 'no VERSION file to count from'):
                cut(root, 'patch', DAY)
            self.assertEqual(cut(root, '1.0.0', DAY), '1.0.0', 'a version named outright starts the count')

    def test_a_git_command_that_fails_stops_the_release_with_what_git_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            with self.assertRaisesRegex(ReleaseError, r'git rev-parse --verify no-such-ref failed: .+'):
                release.git(root, 'rev-parse', '--verify', 'no-such-ref')
            self.assertEqual(release.git(root, 'rev-parse', '-q', '--verify', 'no-such-ref', check=False), '')


class CommandTests(unittest.TestCase):
    """The command itself, pointed at a temporary repository instead of this checkout."""

    def run_main(self, root, *arguments):
        real = release.git

        def only_in_the_test_repository(where, *args, **kwargs):
            # Fail closed: a release cut in the project's own checkout would be a real one.
            if Path(where) != root:
                raise AssertionError(f'release.py reached outside the test repository: {where}')
            return real(where, *args, **kwargs)

        printed = io.StringIO()
        with patch.object(release, 'ROOT', root), patch.object(release, 'git', only_in_the_test_repository), \
                patch.object(sys, 'argv', ['release.py', *arguments]), contextlib.redirect_stdout(printed):
            release.main()
        return printed.getvalue()

    def test_without_a_target_it_shows_what_is_waiting_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            first = self.run_main(root)
            self.assertIn('VERSION: 1.0.0\nLast release: none yet\n', first)
            self.assertIn('Cut the first one with: python3 scripts/release.py 1.0.0', first)
            cut(root, '1.0.0', DAY)
            self.assertIn('Last release: v1.0.0\nNothing is waiting to be released.\n', self.run_main(root))
            commit(root, 'page.txt', 'a', 'Add league standings')
            commit(root, 'page.txt', 'b', 'Stop the page scrolling sideways')
            head = git(root, 'rev-parse', 'HEAD').stdout
            self.assertIn('2 commit(s) since v1.0.0:\n  - Add league standings\n  - Stop the page scrolling sideways\n', self.run_main(root))
            self.assertEqual((git(root, 'rev-parse', 'HEAD').stdout, released(root)), (head, ['1.0.0']))

    def test_a_cut_release_prints_the_publishing_command_and_pushes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            git(tmp, 'init', '--quiet', '--bare', 'remote.git')
            git(root, 'remote', 'add', 'origin', str(Path(tmp)/'remote.git'))
            printed = self.run_main(root, '1.0.0')
            self.assertIn('Release 1.0.0 is committed and tagged v1.0.0 on develop. Nothing has been pushed.', printed)
            self.assertIn('    PUBLISH=1 git push --atomic origin develop develop:main v1.0.0\n', printed)
            self.assertEqual(released(root), ['1.0.0'])
            self.assertEqual(git(root, 'ls-remote', 'origin').stdout, '', 'the remote has received nothing')

    def test_it_says_when_the_clone_lacks_the_current_publish_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            notice = 'This clone does not have the current publish guard.'
            self.assertIn(notice, self.run_main(root, '1.0.0'))
            (root/'scripts'/'hooks').mkdir(parents=True)
            shutil.copy(ROOT/'scripts'/'hooks'/'pre-push', root/'scripts'/'hooks'/'pre-push')
            git(root, 'add', 'scripts')
            git(root, 'commit', '--quiet', '-m', 'Track the publish guard')
            (root/'.git'/'hooks'/'pre-push').write_text('#!/bin/sh\nexit 0\n')
            self.assertIn(notice, self.run_main(root, 'patch'), 'an older copy of the guard is not the current one')
            shutil.copy(root/'scripts'/'hooks'/'pre-push', root/'.git'/'hooks'/'pre-push')
            commit(root, 'page.txt', 'a', 'Add a page')
            self.assertNotIn(notice, self.run_main(root, 'patch'))
            self.assertEqual(released(root), ['1.0.0', '1.0.1', '1.0.2'])

    def test_a_refused_release_ends_with_the_reason_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            (root/'VERSION').write_text('1.0.0\nunsaved\n')
            with self.assertRaises(SystemExit) as stopped:
                self.run_main(root, '1.0.0')
            self.assertEqual(str(stopped.exception), 'Not released: The working tree has uncommitted changes; commit or remove them first.')
            self.assertEqual((released(root), (root/'CHANGELOG.md').exists()), ([], False))


class PublishGuardTests(unittest.TestCase):
    def push(self, root, *refs, publish=True):
        return git(root, 'push', '--atomic', 'origin', *refs, env={'PUBLISH': '1' if publish else ''})

    def test_main_accepts_only_a_tagged_release_pushed_on_purpose(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            git(tmp, 'init', '--quiet', '--bare', 'remote.git')
            git(root, 'remote', 'add', 'origin', str(Path(tmp)/'remote.git'))
            shutil.copy(ROOT/'scripts'/'hooks'/'pre-push', root/'.git'/'hooks'/'pre-push')
            remote_main = lambda: git(root, 'ls-remote', 'origin', 'refs/heads/main').stdout.split()[:1]

            self.assertEqual(self.push(root, 'develop').returncode, 0, 'develop is never guarded')
            refused = self.push(root, 'develop:main', publish=False)
            self.assertIn('Push to main refused', refused.stderr)
            untagged = self.push(root, 'develop:main')
            self.assertIn('this commit is not a release', untagged.stderr)
            self.assertIn('no tag v1.0.0 points at it', untagged.stderr)

            cut(root, '1.0.0', DAY)
            forgotten = self.push(root, 'develop', 'develop:main')
            self.assertIn('the tag v1.0.0 is not on the remote', forgotten.stderr)
            self.assertEqual(remote_main(), [], 'nothing reached main while refused')
            unasked = self.push(root, 'develop', 'develop:main', 'v1.0.0', publish=False)
            self.assertNotEqual(unasked.returncode, 0)
            self.assertEqual(remote_main(), [])

            published = self.push(root, 'develop', 'develop:main', 'v1.0.0')
            self.assertEqual(published.returncode, 0, published.stderr)
            release = git(root, 'rev-parse', 'HEAD').stdout.split()
            self.assertEqual(remote_main(), release)

            commit(root, 'page.txt', 'a', 'Add a page')
            later = self.push(root, 'develop', 'develop:main')
            self.assertIn('no tag v1.0.0 points at it', later.stderr)
            self.assertEqual(remote_main(), release, 'work after a release stays off main until it is released')
            cut(root, 'patch', DAY)
            self.assertEqual(self.push(root, 'develop', 'develop:main', 'v1.0.1').returncode, 0)
            self.assertEqual(self.push(root, 'v1.0.0^{commit}:main', '--force').returncode, 0, 'an earlier release can be put back')
            self.assertEqual(remote_main(), release)


if __name__ == '__main__':
    unittest.main()
