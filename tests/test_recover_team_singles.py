"""Recovery is limited to reviewed singles. The parent stays excluded."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the shared fixtures
import recover_team_singles as team_singles  # noqa: E402
from build import mark_reviewed_singles, club_players
from offline_recovery import Archive, person, rubber, unused  # noqa: E402
from recover_team_singles import checked_rows, DataError, evidence  # noqa: E402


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


class TeamSinglesRunTests(unittest.TestCase):
    """The whole recovery on a synthetic archive: two disputed team matches, a competition each,
    with eleven sound singles in both."""

    def prepare(self, edit=None, base=None, fixtures=2):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        archive = Archive(tmp.name)
        for event in ('9', '10'):
            archive.event(event)
            archive.single(event, f'ttscore-game-{event}', person(101, 'HOME1'), person(201, 'AWAY1'), f'2025-01-{event:0>2}')
            archive.coverage['leagues'][event] = {'singles_imported': 1}
        archive.review = {}
        for n in range(1, fixtures+1):
            game, day, event = f'50{n}', f'2025-10-0{n}', str(8+n)
            lines = [rubber(f'{n}{i:02}', (str(i), person(100+i, f'HOME{i}')), (str(50+i), person(200+i, f'AWAY{i}')), '11:5|11:5|11:5', '3-0')
                     for i in range(1, 12)]
            lines += [rubber(f'{n}99', ('1', person(101, 'HOME1')), ('52', person(202, 'AWAY2')), '11:5|11:5|11:5', '3-0', winner='77'), unused(f'{n}98')]
            part = {'lines': lines, 'clubs': ['Club A', 'Club B'], 'total': [6, 5]}
            if edit and n == 1:
                edit(part)
            source, sheet = archive.fixture(event, game, day, part['lines'], clubs=part['clubs'], total=part['total'], publish=False, shown=part.get('shown'))
            archive.issue(event, game, 'fixture_winner_disagrees', sheet)
            archive.review[game] = {'event': event, 'matches': [f'ttscore-team-game-{n}{i:02}' for i in range(1, 12)], 'excluded_row': f'{n}99',
                                    'reason': 'fixture_winner_disagrees', 'schedule': source, 'schedule_sha256': archive.sha(source),
                                    'sheet': sheet, 'sheet_sha256': archive.sha(sheet), 'checked_utc': 'x'}
        for i in range(1, 12):
            archive.player(person(100+i, f'HOME{i}'))
            archive.player(person(200+i, f'AWAY{i}'))
        if base:
            base(archive)
        archive.export()
        (archive.base/'standings').mkdir()
        (archive.base/'standings'/'provenance.json').write_text(json.dumps({'coverage': {'standings': [
            {'event': str(8+n), 'group': f'750{n}', 'category': 'Men'} for n in range(1, fixtures+1)]}}))
        return archive

    def recover(self, archive):
        with archive.pin(team_singles, archive.review, sha='REVIEW_SHA'):
            archive.recover(team_singles)

    def test_the_sound_singles_join_the_archive_and_the_dispute_stays_open(self):
        archive = self.prepare()
        self.recover(archive)
        before, after = archive.rows('matches', archive.base), archive.rows('matches')
        self.assertEqual({ident: after[ident] for ident in before}, before, 'nothing published before is changed')
        self.assertEqual(set(after)-set(before), {match for spec in archive.review.values() for match in spec['matches']})
        row = after['ttscore-team-game-203']
        self.assertEqual([row[k] for k in ('date', 'player1_id', 'player2_id', 'winner_id', 'games', 'category', 'round', 'event_id')],
                         ['2025-10-02', 'httf-103', 'httf-203', 'httf-103', '11:5|11:5|11:5', 'Men', '1', 'ttscore-10'])
        self.assertNotIn('fixture_id', row, 'the disputed team match itself is not published')
        self.assertEqual(archive.rows('fixtures'), {})
        coverage = archive.after()
        for event in ('9', '10'):
            self.assertEqual((coverage['events'][event]['singles'], coverage['leagues'][event]['singles_imported']), (12, 12))
        self.assertEqual(coverage['reviewed_team_singles'], archive.review)
        self.assertEqual(len(coverage['issues']), 2, 'the source\'s issues remain')
        archive.base, archive.out = archive.out, archive.root/'again'
        with self.assertRaisesRegex(DataError, 'already applied'):
            self.recover(archive)

    def test_a_page_that_says_something_else_stops_the_recovery_with_nothing_written(self):
        def line(n, **values):
            return lambda part: part['lines'][n]['team_games'].update(values)
        for name, edit, said in (
                ('the dispute is settled', line(11, Winner='1'), 'no longer disputed'),
                ('another dispute', line(11, Winner='1', Score='2-0'), 'Unexpected fixture issue'),
                ('a rubber more', lambda p: p['lines'].append(rubber('55', ('1', person(101, 'HOME1')), ('53', person(203, 'AWAY3')), '11:1|11:1|11:1', '3-0')), 'Unexpected row'),
                ('a rubber less', lambda p: p['lines'].pop(0), 'Sheet scope changed'),
                ('doubles', line(0, Home_2='60', Away_2='61'), 'Expected singles'),
                ('an athlete nobody knows', lambda p: p['lines'][0].update(homep_1=person(999, 'NOBODY')), 'Unknown registration'),
                ('an athlete without a number', lambda p: p['lines'][0].update(homep_1=person('', 'NOBODY')), 'Unknown registration'),
                ('another name', lambda p: p['lines'][0].update(homep_1=person(101, 'SIGMA')), 'Identity mismatch'),
                ('the same pair twice', lambda p: p['lines'][1].update(homep_1=p['lines'][0]['homep_1'], awayp_1=p['lines'][0]['awayp_1']), 'Possible duplicate'),
                ('the dispute twice', lambda p: p['lines'].append(p['lines'][11]), 'Sheet scope changed'),
                ('another rubber in dispute', lambda p: (p['lines'][0]['team_games'].update(Winner='77'), p['lines'][11]['team_games'].update(Winner='1')), 'Dispute changed'),
                ('a place left open', line(0, Home='0'), 'Invalid ttscore-team-game-101'),
                ('an athlete against himself or herself', lambda p: p['lines'][0].update(awayp_1=p['lines'][0]['homep_1']), 'Possible duplicate'),
                ('a walkover', lambda p: p.update(shown={4: 'W.O'}), 'Ambiguous fixture'),
                ('one club against itself', lambda p: p.update(clubs=['Club A', 'Club A']), 'Ambiguous fixture')):
            with self.subTest(name), self.assertRaisesRegex(DataError, said):
                archive = self.prepare(edit)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_an_archive_or_review_other_than_the_reviewed_one_is_refused(self):
        def another_sheet(archive):
            archive.review['501']['sheet'] = archive.review['502']['sheet']
            archive.issue('9', '501', 'fixture_winner_disagrees', archive.review['502']['sheet'])
        for name, base, fixtures, said in (
                ('half the review', None, 1, 'Wrong recovery size'),
                ('a changed schedule', lambda a: a.review['501'].update(schedule_sha256='0'*64), 2, 'Changed schedule for 9'),
                ('a changed sheet', lambda a: a.review['501'].update(sheet_sha256='0'*64), 2, 'Changed sheet for 9'),
                ('no such issue', lambda a: a.coverage['issues'].clear(), 2, 'Missing fixture issue'),
                ('the sheet of another match', another_sheet, 2, 'not for this fixture'),
                ('the team match published', lambda a: a.fixture('9', '501', '2025-10-01', []), 2, 'already present'),
                ('the disputed rubber published', lambda a: a.single('9', 'ttscore-team-game-199', person(101, 'HOME1'), person(202, 'AWAY2'), '2025-10-01'), 2, 'already present'),
                ('a rubber published', lambda a: a.single('9', 'ttscore-team-game-101', person(101, 'HOME1'), person(203, 'AWAY3'), '2025-10-01'), 2, 'Invalid ttscore-team-game-101'),
                ('the pair met that day already', lambda a: a.single('9', 'ttscore-game-2', person(201, 'AWAY1'), person(101, 'HOME1'), '2025-10-01'), 2, 'Possible duplicate'),
                ('another count', lambda a: a.coverage['leagues']['9'].update(singles_imported=5), 2, 'Stale coverage')):
            with self.subTest(name), self.assertRaisesRegex(DataError, said):
                archive = self.prepare(base=base, fixtures=fixtures)
                self.recover(archive)
            self.assertFalse(archive.out.exists())
        archive = self.prepare(edit=lambda p: p['lines'][0].update(homep_1=person('', 'NOBODY')),
                               base=lambda a: a.importer.player('', 'NOBODY A', '9-1', a.listing))
        with self.assertRaisesRegex(DataError, 'Unknown registration'):  # known here, but by no federation number
            self.recover(archive)
        archive = self.prepare()
        with archive.pin(team_singles, archive.review, sha='REVIEW_SHA'):
            (archive.root/'review.json').write_text('{}')
            with self.assertRaisesRegex(DataError, 'Review has changed'):
                archive.recover(team_singles)

    def test_it_writes_only_to_a_new_folder_outside_the_archive_and_its_evidence(self):
        archive = self.prepare()
        (archive.root/'there').mkdir()
        for out in (archive.root/'there', archive.base, archive.base/'sub', archive.capture/'sub', team_singles.ROOT/'imports'/'sub'):
            archive.out = out
            with self.subTest(out.name), self.assertRaisesRegex(DataError, 'new staging folder'):
                self.recover(archive)
