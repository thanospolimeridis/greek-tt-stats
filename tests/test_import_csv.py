import contextlib
import csv
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import import_csv
from import_csv import build, DataError, parse_games
ROOT=Path(__file__).resolve().parents[1]
SOURCE='https://app.ttscore.io/example'

def write_csv(folder,name,headers,rows):
    with (folder/f'{name}.csv').open('w',encoding='utf8',newline='') as fh:
        writer=csv.DictWriter(fh,fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)
        self.seed=ROOT/'data'/'verified_events.json'
        write_csv(self.path,'clubs',['id','name'],[{'id':'c1','name':'Club A'},{'id':'c2','name':'Club B'}])
        write_csv(self.path,'players',['id','name','club_id'],[{'id':'p1','name':'Test Player A','club_id':'c1'},{'id':'p2','name':'Test Player B','club_id':'c2'}])
        self.match={'id':'m1','event_id':'ttscore-777','date':'2026-02-03','player1_id':'p1','player2_id':'p2','winner_id':'p1','status':'completed','score1':'3','score2':'1','games':'11:8|9:11|13:11|11:7','source_url':'https://app.ttscore.io/example'}
        self.headers=list(self.match)
    def tearDown(self):self.tmp.cleanup()
    def import_match(self,match):
        write_csv(self.path,'matches',self.headers,[match])
        return build(self.path,self.seed)
    def test_seed_has_only_real_event_metadata(self):
        data=build(self.path,self.seed)
        self.assertGreaterEqual(len(data['events']),10)
        self.assertEqual(data['meta']['data_coverage'],'event_catalog_only')
        self.assertEqual(len(data['matches']),0)
    def test_completed_match(self):
        data=self.import_match(self.match)
        self.assertEqual(data['matches'][0]['games'],[[11,8],[9,11],[13,11],[11,7]])
        self.assertEqual(data['meta']['verified_results'],1)
    def test_games_derive_set_score(self):
        m=self.match.copy()
        m['score1']=m['score2']=''
        data=self.import_match(m)
        self.assertEqual(data['matches'][0]['score1'],3)
        self.assertEqual(data['matches'][0]['score2'],1)
    def test_mismatch_rejected(self):
        m=self.match.copy()
        m['winner_id']='p2'
        with self.assertRaisesRegex(DataError,'winner and set score disagree'):self.import_match(m)
    def test_wrong_game_score_rejected(self):
        m=self.match.copy()
        m['games']='11:8|11:9|11:7'
        with self.assertRaisesRegex(DataError,'set score and individual games'):self.import_match(m)
    def test_missing_player_rejected(self):
        m=self.match.copy()
        m['player2_id']='missing'
        with self.assertRaisesRegex(DataError,'invalid player'):self.import_match(m)
    def test_missing_provenance_rejected(self):
        m=self.match.copy()
        m['source_url']=''
        with self.assertRaisesRegex(DataError,'needs source_url'):self.import_match(m)
    def test_html_source_rejected(self):
        m=self.match.copy()
        m['source_url']='javascript:alert(1)'
        with self.assertRaisesRegex(DataError,'Invalid public source URL'):self.import_match(m)
    def test_parser(self):
        self.assertEqual(parse_games('11-5|8:11','test'),[[11,5],[8,11]])
        with self.assertRaises(DataError):parse_games('11:11','test')

class ValidationRegressionTests(unittest.TestCase):
    setUp = ImportTests.setUp
    tearDown = ImportTests.tearDown
    import_match = ImportTests.import_match
    def test_reproducible_build(self):
        self.assertEqual(build(self.path,self.seed),build(self.path,self.seed))
    def test_invalid_finished_games(self):
        for game in ('1:0','11:10','12:8','15:12','0:0'):
            with self.subTest(game=game),self.assertRaises(DataError):parse_games(game,'test')
    def test_partial_aggregate_mismatch(self):
        m={**self.match,'score1':'2','score2':''}
        with self.assertRaisesRegex(DataError,'do not agree'):self.import_match(m)
    def test_impossible_match_score(self):
        m={**self.match,'score1':'2','score2':'1','games':''}
        with self.assertRaisesRegex(DataError,'best_of'):self.import_match(m)
    def test_games_after_decision(self):
        m={**self.match,'games':'11:5|11:5|11:5|5:11'}
        with self.assertRaisesRegex(DataError,'after match'):self.import_match(m)
    def test_duplicate_headers(self):
        (self.path/'clubs.csv').write_text('id,name,name\nc1,A,B\n')
        with self.assertRaisesRegex(DataError,'duplicate columns'):build(self.path,self.seed)
    def test_overfull_row(self):
        (self.path/'clubs.csv').write_text('id,name\nc1,A,unexpected\n')
        with self.assertRaisesRegex(DataError,'column count'):build(self.path,self.seed)
    def test_source_manifest_tampering(self):
        (self.path/'provenance.json').write_text('{"csv_sha256":{}}')
        with self.assertRaisesRegex(DataError,'hashes'):build(self.path,self.seed)
    def test_duplicate_seed_rejected(self):
        seed=json.loads(self.seed.read_text());seed.append(seed[0]);path=self.path/'seed.json';path.write_text(json.dumps(seed))
        with self.assertRaisesRegex(DataError,'duplicate'):build(self.path,path)
    def test_fixture_requires_source(self):
        row={'id':'f1','event_id':'ttscore-777','home_club_id':'c1','away_club_id':'c2','status':'completed','home_score':'4','away_score':'0'}
        write_csv(self.path,'fixtures',list(row),[row])
        with self.assertRaisesRegex(DataError,'source_url'):build(self.path,self.seed)

class DoublesValidationTests(unittest.TestCase):
    setUp = ImportTests.setUp
    tearDown = ImportTests.tearDown
    def double(self, **changes):
        row={'id':'d1','event_id':'ttscore-777','date':'2026-02-03','side1_name':'A / B','side2_name':'C / D','winner_side':'1','status':'completed','score1':'3','score2':'0','games':'11:5|11:5|11:5','source_url':'https://app.ttscore.io/test','best_of':'5',**changes}
        write_csv(self.path,'doubles',list(row),[row]);return build(self.path,self.seed)
    def test_pair_labels_do_not_create_athletes(self):
        result=self.double()
        self.assertEqual(len(result['players']),2)
        self.assertEqual(len(result['matches']),0)
        self.assertEqual(len(result['doubles']),1)
        self.assertEqual(result['meta']['events_with_results'],1)
        self.assertEqual(result['meta']['data_coverage'],'imported_match_records')
    def test_false_identity_claim_rejected(self):
        with self.assertRaisesRegex(DataError,'identity status'):
            self.double(identity_status='resolved_members')
    def test_winner_must_match_pair_score(self):
        with self.assertRaises(DataError):self.double(winner_side='2')
    def test_partial_member_identity_rejected(self):
        with self.assertRaises(DataError):self.double(player1_id='p1')
    def test_games_after_decision_rejected(self):
        with self.assertRaises(DataError):self.double(score2='1',games='11:5|11:5|11:5|5:11')
    def test_invalid_format_rejected(self):
        with self.assertRaises(DataError):self.double(best_of='4')
    def test_a_pair_match_of_an_event_that_is_not_listed_is_refused(self):
        with self.assertRaisesRegex(DataError,'d1: missing doubles event'):self.double(event_id='ttscore-0')
    def test_only_a_completed_pair_match_won_by_side_1_or_2_is_supported(self):
        for changes in ({'status':'walkover'},{'winner_side':'3'},{'winner_side':'A / B'}):
            with self.subTest(**changes),self.assertRaisesRegex(DataError,'d1: unsupported doubles outcome'):self.double(**changes)
    def test_a_pair_match_fixture_must_be_a_listed_fixture_of_the_same_event(self):
        fixture={'id':'f1','event_id':'ttscore-777','home_club_id':'c1','away_club_id':'c2','status':'scheduled','source_url':SOURCE}
        write_csv(self.path,'events',['id','name','season','source_url'],[{'id':'e2','name':'Another event','season':'2025-26','source_url':SOURCE}])
        write_csv(self.path,'fixtures',list(fixture),[fixture,{**fixture,'id':'f2','event_id':'e2'}])
        self.assertEqual(self.double(fixture_id='f1')['doubles'][0]['fixture_id'],'f1')
        for fixture_id in ('f9','f2'):
            with self.subTest(fixture_id=fixture_id),self.assertRaisesRegex(DataError,'d1: invalid doubles fixture'):
                self.double(fixture_id=fixture_id)


class RuleTests(unittest.TestCase):
    """What the rule tests below share: the two clubs and two athletes of ImportTests, in a temporary folder."""
    setUp = ImportTests.setUp
    tearDown = ImportTests.tearDown

    def put(self, kind, *rows):
        write_csv(self.path, kind, list(dict.fromkeys(key for row in rows for key in row)), rows)

    def build(self):
        return build(self.path, self.seed)

    def refused(self, message):
        return self.assertRaisesRegex(DataError, re.escape(message))


class SourceFileRuleTests(RuleTests):
    def seed_of(self, *events):
        path = self.path/'seed.json'
        path.write_text(json.dumps(events), encoding='utf-8')
        return path

    def test_a_date_that_is_not_a_calendar_day_is_refused_with_its_file_and_row(self):
        self.put('matches', {**self.match, 'date': '2026-02-30'})
        with self.refused('matches.csv:2: invalid ISO date: 2026-02-30'):
            self.build()

    def test_an_empty_required_field_is_refused_with_its_file_and_row(self):
        self.put('clubs', {'id': 'c1', 'name': 'Club A'}, {'id': 'c2', 'name': ' '})
        with self.refused('clubs.csv:3: required field name is empty'):
            self.build()

    def test_a_file_without_a_required_column_is_refused(self):
        self.put('clubs', {'id': 'c1', 'title': 'Club A'})
        with self.refused("clubs.csv: missing columns ['name']"):
            self.build()

    def test_a_game_that_is_not_two_numbers_is_refused(self):
        for games in ('11:8|eleven:9', '11:8|', '11/8'):
            with self.subTest(games=games), self.refused('m1: invalid game score'):
                parse_games(games, 'm1')
        self.put('matches', {**self.match, 'games': '11:8|9:11|13:11|w/o'})
        with self.refused("m1: invalid game score 'w/o'"):
            self.build()

    def test_a_seed_event_needs_its_name_season_and_source(self):
        event = {'id': 'ttscore-1', 'name': 'Event', 'season': '2025-26', 'source_url': SOURCE}
        self.assertEqual([e['id'] for e in build(self.path, self.seed_of(event))['events']], ['ttscore-1'])
        for field in ('name', 'season', 'source_url'):
            without = {k: v for k, v in event.items() if k != field}
            for broken in ({**event, field: ''}, without):
                with self.subTest(field=field, given=field in broken), self.refused('Seed event: missing required field'):
                    build(self.path, self.seed_of(broken))

    def test_a_seed_event_date_must_be_a_calendar_day(self):
        event = {'id': 'ttscore-1', 'name': 'Event', 'season': '2025-26', 'source_url': SOURCE, 'start_date': 'in March'}
        with self.refused('Seed event: invalid ISO date: in March'):
            build(self.path, self.seed_of(event))

    def test_an_event_cannot_end_before_it_starts(self):
        event = {'id': 'e1', 'name': 'Event', 'season': '2025-26', 'source_url': SOURCE, 'start_date': '2026-03-02', 'end_date': '2026-03-02'}
        self.put('events', event)
        self.assertEqual(next(e for e in self.build()['events'] if e['id'] == 'e1')['end_date'], '2026-03-02')  # one day is fine
        self.put('events', {**event, 'end_date': '2026-03-01'})
        with self.refused('Event e1: end date precedes start date'):
            self.build()

    def test_an_athlete_of_a_club_that_is_not_listed_is_refused(self):
        self.put('players', {'id': 'p1', 'name': 'Test Player A', 'club_id': ''}, {'id': 'p2', 'name': 'Test Player B', 'club_id': 'c2'})
        self.assertEqual([p['club_id'] for p in self.build()['players']], ['', 'c2'])  # no club at all is allowed
        self.put('players', {'id': 'p1', 'name': 'Test Player A', 'club_id': 'c9'})
        with self.refused('Player p1: missing club c9'):
            self.build()


class MatchRuleTests(RuleTests):
    def imported(self, **changes):
        self.put('matches', {**self.match, **changes})
        return self.build()

    def match_of(self, **changes):
        return self.imported(**changes)['matches'][0]

    def test_a_match_of_an_event_that_is_not_listed_is_refused(self):
        with self.refused('m1: missing event'):
            self.match_of(event_id='ttscore-0')

    def test_a_status_outside_the_five_known_ones_is_refused(self):
        with self.refused('m1: unsupported status postponed'):
            self.match_of(status='Postponed')

    def test_best_of_is_an_odd_number_up_to_nine_and_five_unless_given(self):
        self.assertEqual(self.match_of()['best_of'], 5)
        self.assertEqual(self.match_of(best_of='7', score1='4', score2='1', games='')['best_of'], 7)
        for best_of in ('0', '4', '11'):
            with self.subTest(best_of=best_of), self.refused('m1: best_of must be an odd number from 1 to 9'):
                self.match_of(best_of=best_of)
        with self.refused("m1:best_of: expected non-negative integer, got '-5'"):
            self.match_of(best_of='-5')

    def test_a_played_match_names_one_of_its_two_players_as_winner(self):
        self.put('players', {'id': 'p1', 'name': 'A'}, {'id': 'p2', 'name': 'B'}, {'id': 'p3', 'name': 'C'})
        for status in ('completed', 'retired', 'walkover'):
            for winner in ('', 'p3'):
                with self.subTest(status=status, winner=winner), self.refused('m1: winner must be one of the players'):
                    self.match_of(status=status, winner_id=winner)

    def test_a_match_that_was_not_played_cannot_name_a_winner(self):
        for status in ('scheduled', 'cancelled'):
            with self.subTest(status=status), self.refused('m1: unplayed match cannot have winner'):
                self.match_of(status=status)

    def test_a_completed_match_needs_a_set_score_or_its_games(self):
        for scores in ({'score1': '', 'score2': ''}, {'score1': '3', 'score2': ''}):
            with self.subTest(**scores), self.refused('m1: completed match needs set score or game scores'):
                self.match_of(games='', **scores)

    def test_a_walkover_keeps_its_winner_without_a_score_and_is_not_a_verified_result(self):
        data = self.imported(status='Walkover', games='', score1='', score2='')
        row = data['matches'][0]
        self.assertEqual((row['status'], row['winner_id'], row['games'], row['score1'], row['score2']), ('walkover', 'p1', [], None, None))
        self.assertEqual((data['meta']['verified_results'], data['meta']['events_with_results']), (0, 0))

    def test_a_retired_match_may_stop_in_the_middle_of_a_game(self):
        row = self.match_of(status='retired', games='11:8|5:3', score1='1', score2='0')
        self.assertEqual((row['games'], row['score1'], row['score2']), ([[11, 8], [5, 3]], 1, 0))
        with self.refused("m1: invalid completed game score '5:3'"):  # the same games cannot be a completed match
            self.match_of(status='completed', games='11:8|5:3', score1='1', score2='0')

    def test_a_scheduled_match_has_no_winner_and_a_score_given_must_be_a_number(self):
        row = self.match_of(status='scheduled', winner_id='', games='', score1='', score2='')
        self.assertEqual((row['status'], row['score1'], row['score2']), ('scheduled', None, None))
        with self.refused("m1:score2: expected non-negative integer, got '-'"):
            self.match_of(status='scheduled', winner_id='', games='', score1='', score2='-')

    def test_a_club_named_on_a_match_must_be_listed(self):
        self.assertEqual(self.match_of(club1_id='c1', club2_id='c2')['club2_id'], 'c2')
        with self.refused('m1: unknown club c9'):
            self.match_of(club1_id='c1', club2_id='c9')

    def test_a_match_of_a_fixture_shares_its_event_and_its_clubs(self):
        fixture = {'id': 'f1', 'event_id': 'ttscore-777', 'home_club_id': 'c1', 'away_club_id': 'c2', 'status': 'completed',
                   'home_score': '4', 'away_score': '0', 'source_url': SOURCE}
        self.put('events', {'id': 'e2', 'name': 'Another event', 'season': '2025-26', 'source_url': SOURCE})
        self.put('fixtures', fixture, {**fixture, 'id': 'f2', 'event_id': 'e2'})
        self.assertEqual(self.match_of(fixture_id='f1', club1_id='c1', club2_id='c2')['fixture_id'], 'f1')
        for fixture_id in ('f9', 'f2'):  # not listed; listed for another event
            with self.subTest(fixture_id=fixture_id), self.refused('m1: invalid fixture reference'):
                self.match_of(fixture_id=fixture_id, club1_id='c1', club2_id='c2')
        for clubs in ({'club1_id': 'c2', 'club2_id': 'c1'}, {'club1_id': '', 'club2_id': ''}):
            with self.subTest(**clubs), self.refused('m1: fixture clubs disagree'):
                self.match_of(fixture_id='f1', **clubs)


class RankingRuleTests(RuleTests):
    def ranked(self, *changes):
        row = {'id': 'r1', 'player_id': 'p1', 'category': 'Men', 'date': '2026-02-01', 'rank': '1', 'points': '900.5', 'source_url': SOURCE}
        self.put('rankings', *({**row, **change} for change in changes or ({},)))
        return self.build()['rankings']

    def test_a_ranking_keeps_its_rank_as_a_number_and_blank_points_as_unknown(self):
        rows = self.ranked({}, {'id': 'r2', 'player_id': 'p2', 'rank': '2', 'points': ''})
        self.assertEqual([(r['id'], r['rank'], r['points']) for r in rows], [('r1', 1, 900.5), ('r2', 2, None)])

    def test_an_athlete_has_one_place_per_category_and_date(self):
        self.assertEqual(len(self.ranked({}, {'id': 'r2', 'category': 'U21'}, {'id': 'r3', 'date': '2026-03-01'})), 3)
        with self.refused('Duplicate player/category/date ranking'):
            self.ranked({}, {'id': 'r2', 'rank': '2'})

    def test_a_ranking_of_an_athlete_who_is_not_listed_is_refused(self):
        with self.refused('Ranking r1: unknown player'):
            self.ranked({'player_id': 'p9'})

    def test_a_rank_starts_at_one(self):
        with self.refused('Ranking r1: rank must be >=1'):
            self.ranked({'rank': '0'})

    def test_points_are_a_finite_number_that_is_not_negative(self):
        with self.refused('Ranking r1: invalid points'):
            self.ranked({'points': 'many'})
        for points in ('inf', 'nan', '-0.5'):
            with self.subTest(points=points), self.refused('Ranking r1: points must be finite and non-negative'):
                self.ranked({'points': points})


class FixtureRuleTests(RuleTests):
    def fixture(self, **changes):
        row = {'id': 'f1', 'event_id': 'ttscore-777', 'home_club_id': 'c1', 'away_club_id': 'c2', 'status': 'completed',
               'home_score': '4', 'away_score': '0', 'source_url': SOURCE}
        self.put('fixtures', {**row, **changes})
        return self.build()['fixtures'][0]

    def test_a_completed_fixture_keeps_its_score_as_numbers(self):
        row = self.fixture(status='Completed')
        self.assertEqual((row['status'], row['home_score'], row['away_score']), ('completed', 4, 0))

    def test_a_fixture_that_was_not_played_needs_no_score(self):
        for status in ('scheduled', 'cancelled'):
            row = self.fixture(status=status, home_score='', away_score='')
            self.assertEqual((row['status'], row['home_score'], row['away_score']), (status, None, None))

    def test_a_completed_fixture_without_both_scores_is_refused(self):
        for scores in ({'away_score': ''}, {'home_score': ''}):
            with self.subTest(**scores), self.refused('Fixture f1: missing score'):
                self.fixture(**scores)

    def test_a_fixture_of_an_event_or_a_club_that_is_not_listed_is_refused(self):
        with self.refused('Fixture f1: unknown event'):
            self.fixture(event_id='ttscore-0')
        for side in ('home_club_id', 'away_club_id'):
            with self.subTest(side=side), self.refused('Fixture f1: unknown club c9'):
                self.fixture(**{side: 'c9'})

    def test_a_club_cannot_meet_itself(self):
        with self.refused('Fixture f1: identical clubs'):
            self.fixture(away_club_id='c1')

    def test_a_fixture_status_outside_the_three_known_ones_is_refused(self):
        with self.refused('Fixture f1: unknown status'):
            self.fixture(status='walkover')


class ProvenanceRuleTests(RuleTests):
    def manifest(self, **requests):
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.path.glob('*.csv'))}
        (self.path/'provenance.json').write_text(json.dumps({'csv_sha256': hashes, 'requests': requests}), encoding='utf-8')

    def test_a_row_may_only_cite_a_request_its_manifest_lists(self):
        self.put('clubs', {'id': 'c1', 'name': 'Club A', 'source_id': 'a'}, {'id': 'c2', 'name': 'Club B', 'source_id': 'b'})
        self.manifest(a={'status': 200})
        with self.refused('clubs c2: unknown provenance source_id'):
            self.build()
        self.manifest(a={'status': 200}, b={'status': 200})
        self.assertEqual(sorted(self.build()['meta']['provenance']['requests']), ['a', 'b'])


class CommandLineTests(RuleTests):
    """main() in this process; the input, the seed and the output are all in the temporary folder."""

    def setUp(self):
        super().setUp()
        self.seed = self.path/'seed.json'
        self.seed.write_text(json.dumps([{'id': 'ttscore-777', 'name': 'League', 'season': '2025-26', 'source_url': SOURCE}]), encoding='utf-8')
        self.output = self.path/'site'/'data'/'catalog.json'

    def run_main(self):
        self.out, self.err = io.StringIO(), io.StringIO()
        argv = ['import_csv.py', '--input', str(self.path), '--seed', str(self.seed), '--output', str(self.output)]
        with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            import_csv.main()

    def test_the_command_writes_the_catalog_it_built_and_says_what_it_holds(self):
        self.put('matches', self.match)
        self.run_main()
        self.assertEqual(json.loads(self.output.read_text(encoding='utf-8')), json.loads(json.dumps(self.build())))
        self.assertEqual([p.name for p in self.output.parent.iterdir()], ['catalog.json'])  # no temporary file is left
        self.assertRegex(self.out.getvalue(), r"^Built .*catalog\.json \{'events': 1, 'players': 2, 'clubs': 2, 'matches': 1, ")

    def test_a_refused_import_names_the_rule_exits_1_and_leaves_the_catalog_as_it_was(self):
        self.run_main()
        before = self.output.read_bytes()
        self.put('matches', {**self.match, 'player2_id': 'p9'})
        with self.assertRaises(SystemExit) as stop:
            self.run_main()
        self.assertEqual((stop.exception.code, self.err.getvalue(), self.out.getvalue()), (1, 'IMPORT FAILED: m1: invalid player IDs\n', ''))
        self.assertEqual(self.output.read_bytes(), before)
        self.assertEqual([p.name for p in self.output.parent.iterdir()], ['catalog.json'])

    def test_a_seed_that_is_missing_or_is_not_json_fails_the_same_way_and_writes_nothing(self):
        for text in (None, '[{"id": '):
            self.seed.unlink(missing_ok=True)
            if text is not None:
                self.seed.write_text(text, encoding='utf-8')
            with self.subTest(seed=text), self.assertRaises(SystemExit) as stop:
                self.run_main()
            self.assertEqual(stop.exception.code, 1)
            self.assertTrue(self.err.getvalue().startswith('IMPORT FAILED: '))
            self.assertFalse(self.output.parent.exists())


if __name__=='__main__':unittest.main()
