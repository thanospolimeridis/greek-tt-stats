import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import recover_league_510 as league


class RegisteredLeague(unittest.TestCase):
    def test_scope_and_identity(self):
        blob = league.SCOPE.read_bytes()
        self.assertEqual(hashlib.sha256(blob).hexdigest(), league.PIN)
        spec = json.loads(blob)
        self.assertEqual(spec['event'],'510')
        self.assertEqual(spec['group'],'138690')
        self.assertEqual(len(set(spec['matches'])),6)
        self.assertEqual(len(set(spec['excluded_walkovers'])),4)
        self.assertFalse(set(spec['matches']) & set(spec['excluded_walkovers']))
        self.assertEqual(len(set(spec['players'])),4)
        self.assertTrue(all(x.startswith('httf-') for x in spec['players']))
        self.assertEqual(len(spec['evidence']),6)

    def test_missing_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(league.DataError,'evidence'):
                league.sources(Path(d),json.loads(league.SCOPE.read_bytes()),{})

    def test_only_new_destination(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for out in (p,p/'base'/'sub',p/'capture'/'sub',ROOT/'imports'/'other'):
                with self.assertRaisesRegex(league.DataError,'new staging'):
                    league.recover(p/'base',p/'capture',out)
