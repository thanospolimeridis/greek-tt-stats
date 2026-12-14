import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import recover_draw_playoff_gaps as imp
from import_csv import DataError


class DrawPlayoffTests(unittest.TestCase):
    def test_exact_scope(self):
        blob = imp.REVIEW.read_bytes()
        self.assertEqual(imp.digest(blob), imp.SHA)
        spec = json.loads(blob)
        entries = spec['entries']
        self.assertEqual(len(entries), 17)
        self.assertEqual(len({r['event'] for r in entries.values()}), 16)
        self.assertEqual(sum(r['kind']=='doubles' for r in entries.values()), 2)
        self.assertEqual([k for k,r in entries.items() if r['basis']=='team'], ['ttscore-team-game-109150'])
        for key, entry in entries.items():
            row = entry['row']
            self.assertEqual(key, row['id'])
            self.assertIn(row['source_id'],spec['evidence'])
            games = imp.omit_gap(entry['raw'], (int(row['score1']),int(row['score2'])))
            self.assertEqual('|'.join(f'{a}:{b}' for a,b in games), row['games'])
            if entry['kind']=='doubles':
                self.assertEqual(row['identity_status'],'source_pair_labels_only')
                self.assertNotIn('player1_id',row)
        self.assertEqual(entries['ttscore-game-229182']['row']['games'], '8:11|7:11|0:11')

    def test_unreviewed_data_fails_closed(self):
        with patch.object(imp, 'SHA', 'changed'), self.assertRaisesRegex(DataError,'Review changed'):
            imp.recover(Path('unused'),Path('unused2'),Path('unused3'))

    def test_no_invented_scores(self):
        for raw in ('11:1|11:3|11:9','11:1|11:3|11:9|0:0','0:0|11:1|11:3|11:9',
                    '11:1|0:0|0:0|11:3|11:9','11:0|0:0|11:0|11:0','11:1|0:0|11:3|11:9|11:2'):
            with self.assertRaises(DataError):
                imp.omit_gap(raw,(3,0))
