"""Recovery is limited to reviewed singles. The parent stays excluded."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from build import mark_reviewed_singles, club_players
from recover_team_singles import checked_rows, DataError, evidence


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(event='9', matches=['ttscore-team-game-1'], excluded_row='2',
                         reason='fixture_winner_disagrees', sheet='s', sheet_sha256='a',
                         schedule='p', schedule_sha256='b')
        good = dict(ID='1', Score='3-0', Home='11', Away='12', Winner='11', Countable='1', Winsets='3')
        self.rows = [dict(team_games=good), dict(team_games=dict(good, ID='2', Winner='17'))]

    def test_exact_row_scope(self):
        self.assertEqual(list(checked_rows(self.rows, self.spec)), self.spec['matches'])
        for bad in [self.rows[1:], self.rows*2, self.rows[:1], self.rows[::-1]+[self.rows[0]]]:
            with self.assertRaises(DataError):
                checked_rows(bad, self.spec)

    def test_no_doubles_or_changed_sheet(self):
        self.rows[0]['team_games']['Home_2'] = '22'
        with self.assertRaises(DataError):
            checked_rows(self.rows, self.spec)
        with self.assertRaises(DataError):
            evidence(None, {'s':{'sha256':'different'}}, self.spec, 'sheet')

    def test_club_stats_require_documented_link(self):
        match = dict(id='ttscore-team-game-1', event_id='ttscore-9', player1_id='a', player2_id='b',
                     winner_id='a', club1_id='x', club2_id='y', status='completed', source_id='s',
                     source_url='https://app.ttscore.io/game-team.php?game=10&customer=24')
        scope = {'10':self.spec}
        coverage = dict(issues=[dict(game='10',event='9',reason=self.spec['reason'])],reviewed_team_singles=scope)
        prov = dict(coverage=coverage,requests={'s':dict(sha256='a'),'p':dict(sha256='b')})
        data = dict(matches=[match],fixtures=[],meta=dict(provenance=prov))
        self.assertFalse(club_players(data))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'data').mkdir()
            (root/'data/reviewed-team-singles.json').write_text(json.dumps(scope))
            mark_reviewed_singles(data, root)
            self.assertEqual(club_players(data), {'x':[['ttscore-9','a',1,1]],'y':[['ttscore-9','b',1,0]]})
            self.assertFalse(match.get('fixture_id'))
            data['fixtures'].append({'id':'ttscore-game-10'})
            with self.assertRaises(ValueError):
                mark_reviewed_singles(data, root)
