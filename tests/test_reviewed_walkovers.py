import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import reviewed_walkovers as review


class WalkoverReview(unittest.TestCase):
    def setUp(self):
        self.path = ROOT/'data'/'reviewed-walkovers.json'
        self.spec = json.loads(self.path.read_bytes())
        self.requests = {key: {'sha256': sha} for key, sha in self.spec['evidence'].items()}
        self.events = {'ttscore-672'}

    def test_scope_and_integrity(self):
        spec = review.load(self.path, self.requests, self.events)
        self.assertEqual(len(spec['evidence']), 54)
        self.assertEqual(len({row['id'] for row in spec['groups']}), 25)
        self.assertEqual(len({row['event_id'] for row in spec['groups']}), 18)
        pairs = spec['duplicate_fixture']['references']
        self.assertEqual(len(pairs), 4)
        self.assertEqual(len({x for p in pairs for x in p}), 8)
        self.requests.pop(next(iter(self.requests)))
        with self.assertRaises(ValueError):
            review.load(self.path, self.requests, self.events)

    def test_unreviewed_scope(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'not-reviewed.json'
            self.assertIsNone(review.load(path, {}, set()))
            with self.assertRaisesRegex(ValueError, 'missing register'):
                review.load(path, {}, self.events)
            path.write_bytes(self.path.read_bytes()+b' ')
            with self.assertRaisesRegex(ValueError, 'changed scope'):
                review.load(path, {}, self.events)

    def test_bad_group_cannot_disappear(self):
        row = self.spec['groups'][0]
        for m in (None, dict(event_id=row['event_id'], fixture_id='team'),
                  dict(event_id=row['event_id'], status='incomplete')):
            with self.assertRaisesRegex(ValueError, row['id']):
                review.group_entry(m, row)
        data = dict(matches=[], fixtures=[], meta={})
        original = copy.deepcopy(data)
        with self.assertRaises(ValueError):
            review.apply(data, self.spec)
        self.assertEqual(data, original)

    def test_no_inferred_duplicates(self):
        with self.assertRaisesRegex(ValueError, 'fixture pair'):
            review.duplicate_review({'fixtures': []}, {'id': 'other', 'original': review.ORIGINAL}, {})
        with self.assertRaisesRegex(ValueError, 'fixture dates'):
            review.duplicate_review({'fixtures': []}, self.spec['duplicate_fixture'], {})

    def test_counts_separate_history_from_references(self):
        data = dict(historical={'fixtures': [{'results': [1, 2]}]}, walkovers={
            'group': {'results': [3]}, 'team': {'references': [4, 5, 6, 7]}})
        self.assertEqual(review.counts(data), {'historical_results': 3, 'duplicate_references': 4})
