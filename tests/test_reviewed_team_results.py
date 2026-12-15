import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import recover_team_results as imp
from import_csv import DataError


class ReviewedTeamTests(unittest.TestCase):
    def test_pinned_scope(self):
        blob = imp.REVIEW.read_bytes()
        self.assertEqual(imp.digest(blob), imp.SHA)
        spec = json.loads(blob)
        self.assertEqual(len(spec['evidence']), 8)
        self.assertEqual(set(spec['entries']), {'ttscore-team-game-'+s for s in imp.ISSUES})
        for i, t in spec['entries'].items():
            r = t['row']
            self.assertEqual(i, r['id'])
            self.assertIn(t['summary'], spec['evidence'])
            self.assertIn(r['source_id'], spec['evidence'])
            self.assertEqual(t['source_key'], r['source_id'])
            self.assertEqual(t['kind'], 'doubles' if i.endswith('-99953') else 'singles')
            score = tuple(int(r[key]) for key in ('score1','score2'))
            games = [tuple(map(int, s.split(':'))) for s in r['games'].split('|')]
            self.assertTrue(imp.valid_games(games, score, 3))

    def test_reviewed_edits_only(self):
        spec = json.loads(imp.REVIEW.read_bytes())['entries']
        def get(s):
            return spec['ttscore-team-game-'+s]
        a, b = get('105517'), get('112198')
        self.assertEqual(a['row']['games']+'|0:11', a['raw'])
        self.assertEqual(b['raw'].replace('14:12','12:14'), b['row']['games'])
        self.assertEqual((b['declared'],b['row']['score2']), ('3-1','2'))
        self.assertEqual(get('99953')['row']['partner1_id'], 'httf-27684')
        self.assertNotIn('partner1_id', get('109880')['row'])
        for n in ('99953','109880'):
            self.assertEqual(get(n)['raw'], get(n)['row']['games'])

    def test_reject_unreviewed(self):
        with patch.object(imp, 'SHA', 'different'), self.assertRaisesRegex(DataError, 'Review changed'):
            imp.recover(Path('unused'), Path('unused2'), Path('unused3'))
        with self.assertRaisesRegex(DataError, 'Unreviewed ID'):
            imp.corrected({'row': {'id': 'ttscore-team-game-127793'}}, {})
