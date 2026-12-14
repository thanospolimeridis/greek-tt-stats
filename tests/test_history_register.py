import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import history_register as history


class HistoricalSheets(unittest.TestCase):
    def test_exact_review(self):
        blob = (ROOT/'data'/'a2-history.json').read_bytes()
        self.assertEqual(hashlib.sha256(blob).hexdigest(), history.SHA256)
        register = json.loads(blob)
        self.assertIs(register['statistics'], False)
        fixtures = register['fixtures']
        self.assertEqual(len({f['id'] for f in fixtures}), 14)
        self.assertEqual({f['id'] for f in fixtures if not f['results']},
                         {'ttscore-game-244137','ttscore-game-244158'})
        rows = [r for f in fixtures for r in f['results']]
        self.assertEqual(len(rows), 64)
        self.assertEqual(len({r.get('ref', r.get('id')) for r in rows}), 64)
        self.assertEqual(sum('ref' in r for r in rows), 8)
        self.assertEqual([r['id'] for r in rows if 'id' in r and len(r['sides'][0]) == 2],
                         ['ttscore-team-game-113664'])

    def test_missing_register_fails_closed(self):
        with self.assertRaisesRegex(ValueError,'missing register'):
            history.apply({'events':[{'id':history.EVENT}]}, ROOT/'absent.json')

    def test_games(self):
        self.assertEqual(history.tally([[11,4],[12,10],[3,11],[11,7]]), [3,1])
        for bad in ([[11,2]], [[11,10]]*3, [[11,4]]*4):
            with self.assertRaises(ValueError):
                history.tally(bad)
