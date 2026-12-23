"""The backup of the source pages: what goes in, what stays out, when it is made, and that a failed one harms nothing."""
import contextlib
import datetime as dt
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import backup_capture as B  # noqa: E402


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.capture, self.folder, self.state = root/'capture', root/'Dropbox'/'stats webpages', root/'state'
        self.folder.mkdir(parents=True)
        pages = {'ttscore/a1.json': '{"page": 1}', 'ttscore/b2.json': '{"page": 2}',
                 'refresh/2026-12-01/cache/c3.json': '{"page": 3}', 'refresh/2026-12-01/plan.json': '{"as_of": "2026-12-01"}',
                 'rankings/2026-11-24/d4.json': '{"list": 4}', 'update-runs.log': '{"status": "published"}\n',
                 'update-site.log': 'Published.\n',
                 # work output the scripts can make again, and what is never wanted
                 'releases/0001/archive.csv': 'big', 'batch-checkpoints/874.json': '{}', '__pycache__/x.pyc': '',
                 'refresh/__pycache__/y.pyc': ''}
        for name, text in pages.items():
            (self.capture/name).parent.mkdir(parents=True, exist_ok=True)
            (self.capture/name).write_text(text)
        self.pages = pages

    def archives(self, pattern='*.tar.gz'):
        return sorted(p.name for p in self.folder.glob(pattern))

    def members(self, name):
        with tarfile.open(self.folder/name) as archive:
            return [member.name for member in archive]

    def test_the_pages_logs_and_plans_are_kept_and_work_output_is_left_out(self):
        said = B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 7, 7, 45))
        first, weekly = self.archives('pages-first-collection-*'), self.archives('weekly-*')
        self.assertEqual((len(first), weekly), (1, ['weekly-2026-12-07-074500.tar.gz']))
        self.assertEqual(self.members(first[0]), ['ttscore/a1.json', 'ttscore/b2.json'])
        self.assertEqual(self.members(weekly[0]), ['refresh/2026-12-01/cache/c3.json', 'refresh/2026-12-01/plan.json',
                                                   'rankings/2026-11-24/d4.json', 'update-runs.log', 'update-site.log'])
        self.assertIn(f'Backed up the source pages to {self.folder}: {first[0]} (2 pages,', said)
        # Unpacked into an empty folder, they give back the pages exactly.
        restored = self.folder.parent/'restored'
        for name in (*first, *weekly):
            with tarfile.open(self.folder/name) as archive:
                archive.extractall(restored, filter='data')
        for name in ('ttscore/a1.json', 'refresh/2026-12-01/cache/c3.json', 'rankings/2026-11-24/d4.json', 'update-runs.log'):
            self.assertEqual((restored/name).read_text(), self.pages[name])

    def test_the_first_collection_is_written_once_and_again_only_when_its_pages_change(self):
        B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 7, 7, 45))
        first = self.archives('pages-first-collection-*')
        said = B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 14, 7, 45))
        self.assertIn('the first collection (2 pages) is there already', said)
        self.assertEqual(self.archives('pages-first-collection-*'), first)
        (self.capture/'ttscore'/'e5.json').write_text('{"page": 5}')
        B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 21, 7, 45))
        now = self.archives('pages-first-collection-*')
        self.assertEqual(len(now), 2, 'the older one stays beside the new one')
        self.assertEqual(self.members(next(n for n in now if n not in first)), ['ttscore/a1.json', 'ttscore/b2.json', 'ttscore/e5.json'])

    def test_the_newest_eight_weekly_archives_are_kept(self):
        for week in range(10):
            B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 7)+dt.timedelta(weeks=week))
        weekly = self.archives('weekly-*')
        self.assertEqual((len(weekly), weekly[0], weekly[-1]), (8, 'weekly-2026-12-21-000000.tar.gz', 'weekly-2027-02-08-000000.tar.gz'))

    def test_a_backup_is_due_when_missing_or_older_than_what_it_covers(self):
        self.assertTrue(B.due(self.capture, self.folder), 'none made yet')
        B.back_up(self.capture, self.folder)
        self.assertFalse(B.due(self.capture, self.folder))
        hour_ago = time.time()-3600  # the backup was made an hour ago, after everything it covers
        for path in [*self.capture.rglob('*'), *self.folder.glob('*.tar.gz')]:
            if (self.capture/'ttscore') in path.parents:
                continue  # Changing a base page's timestamp would also change its archive signature.
            os.utime(path, (hour_ago-60, hour_ago-60) if self.capture in path.parents else (hour_ago, hour_ago))
        (self.capture/'update-site.log').write_text('Published.\nThis week\'s update has already run.\n')
        self.assertFalse(B.due(self.capture, self.folder), "the update's own output log changes on every start; it does not count")
        (self.capture/'refresh/2026-12-01/plan.json').write_text('{"as_of": "2026-12-01", "staged": "abc"}')
        self.assertTrue(B.due(self.capture, self.folder), 'a cycle changed since')
        B.back_up(self.capture, self.folder, now=dt.datetime(2099, 1, 1))
        self.assertFalse(B.due(self.capture, self.folder))
        for archive in self.folder.glob('pages-first-collection-*'):
            archive.unlink()
        self.assertTrue(B.due(self.capture, self.folder), 'the first collection is missing from the folder')

    def test_an_older_collection_and_a_partial_copy_do_not_hide_a_missing_current_backup(self):
        B.remember(self.state, self.folder, self.capture)
        B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 7))
        old, = self.archives('pages-first-collection-*')
        (self.capture/'ttscore/new.json').write_text('{}')
        self.assertTrue(B.due(self.capture, self.folder))
        B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 14))
        current, = set(self.archives('pages-first-collection-*')) - {old}
        partial = self.folder/(current+'.partial')
        (self.folder/current).rename(partial)
        before = partial.read_bytes()
        self.assertTrue(B.due(self.capture, self.folder))
        self.assertIn(current, B.when_due(self.capture, self.state))
        self.assertIn('ttscore/new.json', self.members(current))
        self.assertTrue((self.folder/old).is_file())
        self.assertEqual(partial.read_bytes(), before)
        self.assertIsNone(B.when_due(self.capture, self.state))

    def test_an_empty_first_collection_needs_no_archive(self):
        for page in (self.capture/'ttscore').iterdir():
            page.unlink()
        B.back_up(self.capture, self.folder)
        self.assertFalse(B.due(self.capture, self.folder))

    def test_a_backup_cut_short_leaves_no_half_archive_and_the_last_good_one_stays(self):
        B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 7))
        before = self.archives('*')
        real_add = tarfile.TarFile.add

        def failing(archive, name, *args, **kwargs):
            if str(name).endswith('plan.json'):
                raise OSError('No space left on device')
            return real_add(archive, name, *args, **kwargs)
        with patch.object(tarfile.TarFile, 'add', failing), self.assertRaisesRegex(OSError, 'No space left'):
            B.back_up(self.capture, self.folder, now=dt.datetime(2026, 12, 14))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), before, 'nothing half-written, nothing removed')

    def test_an_archive_that_does_not_read_back_is_not_kept(self):
        with patch.object(tarfile.TarFile, 'getmembers', lambda archive: []), \
                patch.object(tarfile.TarFile, '__iter__', lambda archive: iter([])), \
                self.assertRaisesRegex(B.BackupError, 'did not read back as it was written'):
            B.back_up(self.capture, self.folder)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_the_folder_is_remembered_outside_the_project_and_must_be_reachable(self):
        self.assertIsNone(B.destination(self.state))
        self.assertIsNone(B.when_due(self.capture, self.state), 'not set up: nothing happens')
        self.assertIn('not set up', B.status(self.state))
        self.assertEqual(B.remember(self.state, self.folder, self.capture), self.folder.resolve())
        self.assertEqual(B.destination(self.state), self.folder.resolve())
        self.assertIn('none made yet', B.status(self.state))
        self.assertIn('Backed up the source pages', B.when_due(self.capture, self.state))
        self.assertIsNone(B.when_due(self.capture, self.state), 'nothing changed since')
        self.assertIn('the newest is weekly-', B.status(self.state))
        with self.assertRaisesRegex(B.BackupError, 'must be outside capture'):
            B.remember(self.state, self.capture/'refresh', self.capture)
        with self.assertRaisesRegex(B.BackupError, 'is not a folder'):
            B.remember(self.state, self.capture/'update-runs.log', self.capture)
        gone = self.folder.parent/'unmounted'
        (self.state/B.SETTING).write_text(f'{gone}\n')
        with self.assertRaisesRegex(B.BackupError, r'is not there \(is Dropbox running\?\)'):
            B.when_due(self.capture, self.state)
        self.assertIn('is not there', B.status(self.state))


    def test_the_command_sets_the_folder_backs_up_by_hand_shows_and_stops(self):
        import refresh

        def command(*arguments):
            printed = io.StringIO()
            with patch.object(refresh, 'CAPTURE', self.capture), patch.dict(os.environ, {'GREEK_TT_STATE': str(self.state)}), \
                    patch.object(sys, 'argv', ['backup_capture.py', *arguments]), contextlib.redirect_stdout(printed):
                B.main()
            return printed.getvalue()
        with self.assertRaisesRegex(SystemExit, 'No backup folder is set'):
            command()
        self.assertIn(f'Backups go to {self.folder.resolve()} from now on', command('--to', str(self.folder)))
        self.assertEqual(list(self.folder.iterdir()), [], 'the weekly job makes the first one')
        self.assertIn('Backed up the source pages', command())
        self.assertIn('the newest is weekly-', command('--status'))
        self.assertIn('Backups are off', command('--off'))
        self.assertIn('not set up', command('--status'))
        self.assertEqual(len(list(self.folder.glob('*.tar.gz'))), 2, 'the archives made stay')


if __name__ == '__main__':
    unittest.main()
