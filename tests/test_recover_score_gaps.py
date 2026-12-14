import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import recover_score_gaps as gaps


class ScoreGapReview(unittest.TestCase):
    def test_exact_scope(self):
        blob = gaps.REVIEW.read_bytes()
        self.assertEqual(hashlib.sha256(blob).hexdigest(), gaps.REVIEW_SHA)
        spec = json.loads(blob)
        entries = spec['entries']
        self.assertEqual(len(entries), 25)
        self.assertEqual(len(spec['evidence']), 72)
        self.assertEqual(sum(r['kind']=='doubles' for r in entries.values()), 1)
        self.assertEqual(sum(r['basis']=='groups' for r in entries.values()), 11)
        for key, entry in entries.items():
            row = entry['row']
            self.assertEqual(row['id'], key)
            score = (int(row['score1']), int(row['score2']))
            cleaned = gaps.omit_gap(entry['raw'], score)
            self.assertEqual('|'.join(f'{a}:{b}' for a,b in cleaned), row['games'])
            self.assertNotIn(entry['event'], {'901','867','881','871'})

    def test_keeps_real_zero_and_deuce(self):
        self.assertEqual(gaps.omit_gap('11:0|0:0|14:12|11:9', (3,0)), [(11,0),(14,12),(11,9)])

    def test_no_other_repairs(self):
        for raw in ('11:2|11:5|11:7','0:0|11:2|11:5|11:7','11:2|11:5|11:7|0:0',
                    '11:2|0:0|0:0|11:5|11:7','11:2|0:0|11:5|11:7|0:11',
                    '11:2|0:0|11:5|12:1','11:0|11:0|0:0|11:0','11:2|0:0|11:5|9:11',
                    '11:7|0:0|11:9|W.O','11:3|0:0|11:4'):
            with self.subTest(raw=raw), self.assertRaises(gaps.DataError):
                gaps.omit_gap(raw, (3,0))

    def test_writes_only_to_new_folder(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'base'
            capture=Path(d)/'capture'
            for out in (Path(d),base/'sub',capture/'sub',ROOT/'imports'/'sub'):
                with self.assertRaisesRegex(gaps.DataError, 'new staging'):
                    gaps.recover(base,capture,out)

    def test_missing_and_duplicate_evidence(self):
        for rows in ([], [1,2]):
            with self.assertRaises(gaps.DataError):
                gaps.only(rows,'result')
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(gaps.DataError):
                gaps.sources(Path(d),json.loads(gaps.REVIEW.read_bytes()),{})
