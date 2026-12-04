"""A release must freeze one validated checkpoint without copying raw captures."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the small archive is shared with the audit tests
import release_batch
from release_batch import freeze_checkpoint, read_bundle, promote
from import_csv import TYPES, DataError
from validate_batch import sha256
from test_validate_batch import COMPLETE, FINISHED, checkpoint, prepared, run, staged


class ReleaseSnapshotTests(unittest.TestCase):
    def bundle(self, folder):
        folder.mkdir()
        hashes = {}
        for kind in TYPES:
            body = b'id,name\r\n'
            (folder/(kind+'.csv')).write_bytes(body)
            hashes[kind+'.csv'] = sha256(body)
        manifest = {'csv_sha256':hashes, 'coverage':{'batch':{'attempted':2}}}
        (folder/'provenance.json').write_text(json.dumps(manifest))
        return manifest

    def test_snapshot_is_idempotent_and_excludes_unrelated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); stage = root/'stage'; self.bundle(stage)
            (stage/'private.body').write_bytes(b'not for publication')
            release = freeze_checkpoint(stage, root/'releases')
            self.assertEqual(set(p.name for p in release.iterdir()), {k+'.csv' for k in TYPES}|{'provenance.json'})
            self.assertEqual(release, freeze_checkpoint(stage, root/'releases'))
            self.assertEqual(read_bundle(release), read_bundle(stage))

    def test_in_progress_export_cannot_be_snapshotted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); stage = root/'stage'; self.bundle(stage)
            (stage/'matches.csv').write_bytes(b'new incomplete export')
            with self.assertRaisesRegex(DataError, 'hashes differ'):
                freeze_checkpoint(stage, root/'releases')
            self.assertFalse((root/'releases').exists())

    def test_checkpoint_change_during_read_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)/'stage'; manifest = self.bundle(stage)
            first = (stage/'provenance.json').read_bytes()
            manifest['coverage']['batch']['attempted'] = 3
            changed = json.dumps(manifest).encode()
            original = Path.read_bytes
            versions = iter((first, changed))
            def advancing_read(path):
                return next(versions) if path.name=='provenance.json' else original(path)
            with patch.object(Path, 'read_bytes', advancing_read):
                with self.assertRaisesRegex(DataError, 'advanced during snapshot'):
                    read_bundle(stage)

    def test_manifest_cannot_copy_non_normalized_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)/'stage'; manifest = self.bundle(stage)
            manifest['csv_sha256']['../private.body'] = 'abc'
            (stage/'provenance.json').write_text(json.dumps(manifest))
            with self.assertRaisesRegex(DataError, 'seven normalized'):
                read_bundle(stage)

    def test_promotion_rejects_missing_replay_or_changed_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); stage = root/'stage'; manifest = self.bundle(stage)
            data = {'meta':{'dataset_sha256':'data'}}
            valid = {'dataset_sha256':'data', 'offline_replayed_competitions':2,
                     'provenance_sha256':sha256((stage/'provenance.json').read_bytes())}
            for field in ('dataset_sha256','offline_replayed_competitions','provenance_sha256'):
                report = {**valid, field:None}
                with self.subTest(field=field), patch('release_batch.build', return_value=data):
                    with self.assertRaisesRegex(DataError, 'exact release'):
                        promote(stage, report, root/'imports', root/'README.md', root/'seed.json')
            self.assertFalse((root/'imports').exists())

    def test_a_frozen_snapshot_altered_afterwards_is_neither_trusted_nor_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); stage = root/'stage'; manifest = self.bundle(stage)
            release = freeze_checkpoint(stage, root/'releases')
            altered = json.dumps(manifest, indent=2)  # says the same, but is no longer what was frozen
            (release/'provenance.json').write_text(altered)
            with self.assertRaisesRegex(DataError, 'refusing to overwrite'):
                freeze_checkpoint(stage, root/'releases')
            self.assertEqual((release/'provenance.json').read_text(), altered)
            self.assertEqual([p.name for p in (root/'releases').iterdir()], [release.name])


README = '# Archive\n\nIntroduction.\n\n## Current coverage\n\n- numbers of the last release\n\n## Use and build\n\nSteps.\n'


class ReleaseCommandTests(unittest.TestCase):
    """release_batch.py as it is run: every folder it reads or writes is named, and lies in the temp folder."""

    def setUp(self):
        prepared(self)
        root = self.archive.root
        self.published, self.readme, self.releases = root/'imports', root/'README.md', root/'releases'
        shutil.copytree(self.archive.baseline, self.published)
        self.readme.write_text(README)

    def release(self, *options, baseline=None):
        a = self.archive
        return json.loads(run(release_batch.main, '--input', a.stage, '--baseline', baseline or a.baseline, '--plan', a.plan_path,
                              '--cache', a.cache, '--releases', self.releases, '--destination', self.published,
                              '--readme', self.readme, *options))

    def public(self):
        """Everything a promotion may change, byte for byte."""
        return {'README.md':self.readme.read_bytes(), **{p.name:p.read_bytes() for p in self.published.iterdir()}}

    def reports(self):
        return sorted(self.releases.glob('*/audit.json'))

    def test_a_checked_batch_is_frozen_audited_and_replayed_without_touching_published_inputs(self):
        a = self.archive
        before = self.public()
        summary = self.release()
        release = Path(summary['release'])
        self.assertEqual((summary['promoted'], summary['checked'], summary['pending'], summary['counts']['matches']), (False, 2, 0, 3))
        self.assertEqual((release.parent, release.name[:5]), (self.releases, '0002-'))
        self.assertEqual({p.name:p.read_bytes() for p in release.iterdir() if p.name != 'audit.json'},
                         {p.name:p.read_bytes() for p in a.stage.iterdir()})
        report = json.loads((release/'audit.json').read_text())
        self.assertEqual((report['source_responses_verified'], report['offline_replayed_competitions']), (3, 2))
        self.assertEqual(report['provenance_sha256'], sha256((a.stage/'provenance.json').read_bytes()))
        self.assertNotIn('previous_release_preserved', report)
        self.assertEqual(self.public(), before)

    def test_promotion_publishes_the_replayed_release_and_rewrites_only_the_coverage_section(self):
        a = self.archive
        summary = self.release('--promote')
        self.assertEqual((summary['promoted'], summary['checked'], summary['pending']), (True, 2, 0))
        staged_files = {p.name:p.read_bytes() for p in a.stage.iterdir()}
        self.assertEqual({p.name:p.read_bytes() for p in self.published.iterdir()}, staged_files)
        report = json.loads((Path(summary['release'])/'audit.json').read_text())
        self.assertEqual(report['previous_release_preserved']['matches'], 1)
        text = self.readme.read_text()
        self.assertTrue(text.startswith('# Archive\n\nIntroduction.\n\n## Current coverage — '), text[:80])
        self.assertTrue(text.endswith('\n\n## Use and build\n\nSteps.\n'), text[-80:])
        self.assertNotIn('numbers of the last release', text)
        self.assertIn('- **4 publicly listed TTScore events**', text)
        self.assertIn('- **3 completed singles matches, 0 doubles matches and 0 team fixtures**, from 3 competitions', text)
        self.assertIn('has checked **2 of 2 additional eligible competitions**. **0 remain queued**, '
                      'and 1 listings remain explicitly deferred', text)
        self.assertIn('dated on or before 20 November 2026', text)
        self.assertIn('The eligible competition queue has been checked', text)
        # Releasing the same checkpoint again reuses its snapshot and publishes the same files.
        self.assertEqual(self.release('--promote'), summary)
        self.assertEqual({p.name:p.read_bytes() for p in self.published.iterdir()}, staged_files)
        self.assertEqual([p.name for p in self.releases.iterdir()], [Path(summary['release']).name])

    def test_an_unfinished_queue_is_released_only_as_an_explicit_checkpoint(self):
        self.archive.collect(FINISHED)
        before = self.public()
        for options in ((), ('--promote',)):
            with self.subTest(options=options), self.assertRaisesRegex(DataError, '1 eligible competitions remain unchecked'):
                self.release(*options)
            self.assertEqual((self.public(), self.reports()), (before, []))
        summary = self.release('--promote', '--allow-pending')
        self.assertEqual((summary['promoted'], summary['checked'], summary['pending']), (True, 1, 1))
        self.assertEqual(Path(summary['release']).name[:5], '0001-')
        text = self.readme.read_text()
        self.assertIn('has checked **1 of 2 additional eligible competitions**. **1 remain queued**', text)
        self.assertIn('Collection continues through the remaining queue', text)

    def test_a_release_that_would_drop_a_published_result_is_not_promoted(self):
        a = self.archive
        # Since the baseline was frozen, the published archive gained a game this release does not hold.
        later = checkpoint(a.cache, FINISHED, [('1', '2026-10-10', ('3', '1')), ('9', '2026-10-11', ('3', '2'))], **COMPLETE)
        staged(a.baseline, a.plan, {FINISHED:later}, self.published)
        before = self.public()
        with self.assertRaisesRegex(DataError, 'Baseline matches record missing: ttscore-game-9'):
            self.release('--promote')
        self.assertEqual((self.public(), self.reports()), (before, []))
        self.assertFalse(self.release()['promoted'])  # on its own terms the release is sound

    def test_a_release_without_its_evidence_or_a_faithful_replay_is_neither_reported_nor_promoted(self):
        a = self.archive
        before = self.public()
        evidence = a.cache/f'{a.listing}.body'
        cited = evidence.read_bytes()
        for problem, refusal in (('evidence edited', 'Source cache differs from published evidence: '+a.listing),
                                 ('page missing', f'Cached replay failed for event {FINISHED}: .*Offline cache miss'),
                                 ('result rescored', 'Offline replay differs from release: matches.csv')):
            with self.subTest(problem=problem):
                if problem == 'evidence edited':
                    evidence.write_bytes(b'edited after it was cited')
                elif problem == 'page missing':
                    self.workers.failures[FINISHED] = 'SourceAccessError: Offline cache miss: GET /customer/24/event/'+FINISHED
                else:
                    self.workers.checkpoints[FINISHED] = checkpoint(a.cache, FINISHED, [('1', '2026-10-10', ('0', '3'))], **COMPLETE)
                try:
                    with self.assertRaisesRegex(DataError, refusal):
                        self.release('--promote')
                    self.assertEqual((self.public(), self.reports()), (before, []))
                finally:
                    evidence.write_bytes(cited)
                    self.workers.failures.clear()
                    self.workers.checkpoints[FINISHED] = a.checkpoints[FINISHED]
        self.assertTrue(self.release('--promote')['promoted'])  # the same release, once its evidence and replay hold

    def test_a_release_compared_with_itself_proves_no_replay_and_is_not_promoted(self):
        before = self.public()
        with self.assertRaisesRegex(DataError, 'Promotion requires successful replay of this exact release'):
            self.release('--promote', baseline=self.archive.stage)
        self.assertEqual(self.public(), before)
        self.assertEqual(self.workers.calls, [])  # nothing was rebuilt from the source cache
        self.assertEqual(json.loads(self.reports()[0].read_text())['offline_replayed_competitions'], 0)

    def test_a_readme_without_the_coverage_section_stops_promotion_before_any_published_file_changes(self):
        self.readme.write_text('# Archive\n\n## Use and build\n\nSteps.\n')
        before = self.public()
        with self.assertRaises(ValueError) as stopped:
            self.release('--promote')
        self.assertNotIsInstance(stopped.exception, DataError)  # the release itself passed every check
        self.assertEqual(len(self.reports()), 1)
        self.assertEqual(self.public(), before)


if __name__ == '__main__':
    unittest.main()
