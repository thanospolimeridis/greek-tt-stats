"""Small synthetic fixtures for the event-local historical importer."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the shared fixtures
import recover_local_singles as local  # noqa: E402
from recover_local_singles import bind, participants, CATEGORY, DAY, DataError, PAIRS, WALKOVERS  # noqa: E402
from offline_recovery import Archive, person, schedule  # noqa: E402


class LocalRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.people = [dict(ID=i, LastName=n, FirstName='First', EventID=506, CategoryID=401,
                            Team=0, AM='', catname=CATEGORY)
                       for i, n in zip((29608,29495,29496,29577,29631), 'ABCDE')]
        self.names = participants(self.people)
        self.cells = ['1', '22-04-10 / 11:00', '2', 'A F. - B F.', '11-1 11-2 11-3', '3 - 0']
        self.row = dict(games=dict(ID='152242', Table='2', Time='11:00', Date=DAY),
                        homep=self.people[0], awayp=self.people[1])

    def test_exact_pair(self):
        self.assertEqual(bind('152242', self.cells, [self.row], self.names), self.people[:2])
        self.assertEqual(len({frozenset(v) for v in PAIRS.values()}), 6)
        self.assertEqual(len(set().union(*PAIRS.values())), 4)
        self.assertFalse(set(PAIRS) & WALKOVERS)

    def test_wrong_category_registration_or_ambiguous_name(self):
        for delta in [dict(AM='27767'), dict(CategoryID=402), dict(LastName='B'), dict(Team=1)]:
            with self.assertRaises(DataError):
                participants([dict(self.people[0], **delta), *self.people[1:]])

    def test_missing_duplicate_or_misdated_day(self):
        for entries in [[], [self.row]*2, [dict(self.row, games=dict(self.row['games'], Date='2022-04-09'))]]:
            with self.assertRaises(DataError):
                bind('152242', self.cells, entries, self.names)

    def test_names_and_order_must_agree(self):
        with self.assertRaises(DataError):
            bind('152242', self.cells, [dict(self.row, homep=self.people[2])], self.names)
        with self.assertRaises(DataError):
            self.cells[3] = 'B F. - A F.'
            bind('152242', self.cells, [dict(self.row, homep=self.people[1], awayp=self.people[0])], self.names)


class LocalRecoveryRunTests(unittest.TestCase):
    """The whole recovery on a synthetic archive: event 506 with fifteen other singles and none of this round robin."""
    NAMES = dict(zip((29495, 29496, 29577, 29608, 29631), ('ALPHA', 'BETA', 'GAMMA', 'DELTA', 'OMEGA')))
    DEFAULTS = {'152241': (29496, 29495), '152245': (29496, 29577), '152251': (29608, 29496), '152253': (29496, 29631)}

    def prepare(self, edit=None, base=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        archive = Archive(tmp.name)
        part = {'roster': [dict(person('', last), ID=ident, EventID=506, CategoryID=401, catname=CATEGORY, Team=0, clubname='Club A')
                           for ident, last in self.NAMES.items()], 'day': [], 'games': []}
        people = {row['ID']: row for row in part['roster']}
        for n, (game, (home, away)) in enumerate(sorted({**PAIRS, **self.DEFAULTS}.items())):
            time = f'1{n}:00'
            part['day'].append({'games': {'ID': game, 'Date': DAY, 'Time': time, 'Table': '2'}, 'homep': dict(people[home]), 'awayp': dict(people[away])})
            part['games'].append([game, str(n), f'22-04-10 / {time}', '2', f'{self.NAMES[home]} A. - {self.NAMES[away]} A.',
                                  *(('W.O', '0 - 3') if game in WALKOVERS else ('5-11 11-4 6-11 7-11', '1 - 3') if game == '152242' else ('11-1 11-2 11-3', '3 - 0'))])
        if edit:
            edit(part)
        archive.event('506')
        for n in range(15):
            archive.single('506', f'ttscore-game-{n}', person(901, 'KAPPA'), person(902, 'LAMBDA'), '2022-04-09')
        archive.importer.club('Club A')
        archive.coverage['leagues']['506'] = {'singles_imported': 0}
        keys = {'schedule': archive.page('/rounds_schedule2.php?group=133014&customer=24', schedule(0, *part['games'])),
                'standings': archive.page('/tournament_groups_league.php?event=506&customer=24', '<div data-id="133014"></div>'),
                'roster': archive.page('/tournament_players.php', part['roster'], {'event': '506'}, cited=False),
                'day': archive.page('/event_schedule.php?event=506&date=2022-04-10', {'data': part['day']}, cited=False)}
        archive.sources = {kind: (key, archive.sha(key)) for kind, key in keys.items()}
        if base:
            base(archive)
        archive.export()
        return archive

    def recover(self, archive):
        with patch.object(local, 'SOURCES', archive.sources):
            archive.recover(local)

    def test_six_played_games_join_the_archive_and_the_walkovers_stay_out(self):
        archive = self.prepare()
        self.recover(archive)
        before, after = archive.rows('matches', archive.base), archive.rows('matches')
        self.assertEqual({ident: after[ident] for ident in before}, before, 'nothing published before is changed')
        self.assertEqual(set(after)-set(before), {'ttscore-game-'+game for game in PAIRS})
        row = after['ttscore-game-152242']
        self.assertEqual({key: row[key] for key in ('date', 'player1_id', 'player2_id', 'winner_id', 'score1', 'score2', 'games', 'phase', 'category', 'round')},
                         {'date': DAY, 'player1_id': 'ttscore-local-506-29608', 'player2_id': 'ttscore-local-506-29495', 'winner_id': 'ttscore-local-506-29495',
                          'score1': '1', 'score2': '3', 'games': '5:11|11:4|6:11|7:11', 'phase': 'groups', 'category': CATEGORY, 'round': '1'})
        self.assertNotIn('fixture_id', row)
        coverage = archive.after()
        self.assertEqual((coverage['events']['506']['singles'], coverage['leagues']['506']['singles_imported']), (21, 6))
        league = coverage['reviewed_individual_leagues']['506']
        self.assertEqual((league['matches'], league['excluded_walkovers'], len(league['players'])), (sorted(PAIRS), sorted(WALKOVERS), 4))
        self.assertNotIn('ttscore-local-506-29496', archive.rows('players'), 'who only appears in walkovers gets no profile')
        archive.base, archive.out = archive.out, archive.root/'again'
        with self.assertRaisesRegex(DataError, 'Already recovered'):
            self.recover(archive)

    def test_a_page_that_says_something_else_stops_the_recovery_with_nothing_written(self):
        def game(n, position, value):
            return lambda part: part['games'][n].__setitem__(position, value)
        for name, edit, said in (
                ('one game less', lambda part: part['games'].pop(), 'Unexpected schedule'),
                ('a walkover that was played', game(0, 5, '11-1 11-1 11-1'), 'Changed walkover'),
                ('no result yet', lambda part: part['games'][1].__setitem__(slice(5, 7), ['', '']), 'Incomplete result'),
                ('another day', game(1, 2, '22-04-11 / 11:00'), 'Incomplete result'),
                ('another table', game(1, 3, '9'), 'date, time or table'), ('another time', game(1, 2, '22-04-10 / 19:00'), 'date, time or table'),
                ('a match over seven games', lambda part: part['games'][1].__setitem__(slice(5, 7), ['11-1 11-1 11-1 11-1', '4 - 0']), 'Incomplete result'),
                ('one name', game(1, 4, 'DELTA A.'), 'two sides'),
                ('a registered athlete', lambda part: part['day'][1]['homep'].update(AM='77'), 'Unverified participant'),
                ('the pairing turned round', lambda part: (part['games'][1].__setitem__(4, 'ALPHA A. - DELTA A.'),
                                                           part['day'][1].update(homep=part['day'][1]['awayp'], awayp=part['day'][1]['homep'])), 'Changed pairing'),
                ('another name that day', lambda part: part['day'][1]['homep'].update(LastName='SIGMA'), 'Unverified participant'),
                ('another name on the page', game(1, 4, 'SIGMA A. - ALPHA A.'), 'Unverified participant'), ('a name written out', game(1, 4, 'DELTA A - ALPHA A.'), 'Unverified participant'),
                ('two of one name', lambda part: part['roster'][0].update(LastName='BETA'), 'Ambiguous name'), ('no name', lambda part: part['roster'][0].update(LastName='', FirstName=''), 'Ambiguous name'),
                ('two under one number', lambda part: part['roster'].append(dict(part['roster'][0], LastName='SIGMA')), 'Unexpected roster'),
                ('another participant', lambda part: part['roster'][0].update(ID=1), 'Unexpected roster'),
                ('a sixth participant', lambda part: part['roster'].append(dict(part['roster'][0], ID=1, LastName='SIGMA')), 'Unexpected roster'),
                ('an unknown club', lambda part: [row.update(clubname='Club Z') for row in part['roster']], 'Unknown affiliation')):
            with self.subTest(name), self.assertRaisesRegex(DataError, said):
                archive = self.prepare(edit)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_an_archive_or_evidence_other_than_the_reviewed_one_is_refused(self):
        def tampered(archive):
            archive.sources['day'] = (archive.sources['day'][0], '0'*64)

        def cited(archive):
            archive.requests[archive.sources['day'][0]] = archive.meta(archive.sources['day'][0])

        def wrong_group(archive):
            key = archive.page('/tournament_groups_league.php?event=506&customer=24', '<div data-id="1"></div>')
            archive.sources['standings'] = key, archive.sha(key)
        def doubles(archive):
            key = archive.page('/rounds_schedule2.php?group=133014&customer=24', schedule(1, *(('9', *['x']*6),)))
            archive.sources['schedule'] = key, archive.sha(key)

        def held(archive):
            archive.data['matches']['ttscore-game-152242'] = {**archive.data['matches'].pop('ttscore-game-1'), 'id': 'ttscore-game-152242'}

        def fixture(archive):
            archive.fixture('506', '7', '2022-04-09', [])
        for name, base, said in (('a changed page', tampered, 'Changed evidence for day'), ('a page already cited', cited, 'already cited'),
                                 ('another group', wrong_group, 'Wrong group'),
                                 ('a sixteenth single', lambda a: a.single('506', 'ttscore-game-99', person(901, 'KAPPA'), person(902, 'LAMBDA'), DAY), 'Unexpected baseline'),
                                 ('another count', lambda a: a.coverage['events']['506'].update(singles=14), 'Unexpected baseline'),
                                 ('a result not counted', lambda a: (a.single('506', 'ttscore-game-99', person(901, 'KAPPA'), person(902, 'LAMBDA'), DAY),
                                                                     a.coverage['events']['506'].update(singles=15)), 'Unexpected baseline'),
                                 ('league results counted', lambda a: a.coverage['leagues']['506'].update(singles_imported=1), 'Unexpected baseline'),
                                 ('a team match', fixture, 'Unexpected baseline'), ('a doubles page', doubles, 'Wrong group or discipline'), ('a result already held', held, 'Already archived'),
                                 ('a profile already there', lambda a: a.importer.player('', 'DELTA A', '506-29608', a.listing), 'Identity or pairing conflict')):
            with self.subTest(name), self.assertRaisesRegex(DataError, said):
                archive = self.prepare(base=base)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_it_writes_only_to_a_new_folder_outside_the_archive_and_its_evidence(self):
        archive = self.prepare()
        archive.root.joinpath('there').mkdir()
        for out in (archive.root/'there', archive.base/'sub', archive.capture/'sub', local.ROOT/'imports'/'sub'):
            archive.out = out
            with self.subTest(out.name), self.assertRaisesRegex(DataError, 'new staging folder'):
                self.recover(archive)
        self.assertFalse((local.ROOT/'imports'/'sub').exists())
