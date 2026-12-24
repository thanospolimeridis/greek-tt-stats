import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
sys.path.insert(0, str(ROOT/'tests'))  # the shared fixtures
import recover_score_gaps as gaps  # noqa: E402
from offline_recovery import Archive, person, rubber, schedule  # noqa: E402
from ttscore import BASE, digest  # noqa: E402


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


HOME, AWAY, HOME2, AWAY2 = (('11', person(901, 'ALPHA')), ('12', person(902, 'BETA')), ('13', person(903, 'GAMMA')), ('14', person(904, 'DELTA')))
CLUBS = ['club-name-'+digest(name.encode())[:16] for name in ('Club A', 'Club B')]


class ScoreGapRunTests(unittest.TestCase):
    """The whole recovery on a synthetic archive: twelve group games, twelve team singles and a team double, one
    competition each, all with a 0-0 in the middle of a score that is otherwise complete."""

    def group_entry(self, archive, n, edit=None):
        event, game, group, day = str(100+n), str(1000+n), str(3000+n), f'2020-03-{n:02}'
        part = {'cells': ['4', f'{day[2:]} / 10:00', '2', 'ALPHA A. - BETA A.', '11-7 9-11 0-0 11-7 13-11', '3 - 1'],
                'matrix': [('21', 'ALPHA A.', ['', '3-1', '3-0'], [2, 0, 4]), ('22', 'BETA A.', ['1-3', '', 'W.O'], [0, 1, 1])],
                'roster': [dict(HOME[1], ID=21, Team='0', EventID=event, CategoryID='5', clubname='Club A'),
                           dict(AWAY[1], ID=22, Team='0', EventID=event, CategoryID='5', clubname='Club B')],
                'day': {'games': {'ID': game, 'Date': day, 'Table': '2', 'AA': 4, 'Time': '10:00'}, 'homep': dict(HOME[1]), 'awayp': dict(AWAY[1])},
                'entry': {}}
        if edit:
            edit(part)
        archive.event(event)
        source = archive.results(event, group, [game, *part['cells']])
        lines = ''.join(f'<tr><td>1</td><td><a onclick="loadPlayer(24,1,{pid})">{name}</a></td>'+''.join(f'<td class="vs">{v}</td>' for v in versus)
                        + ''.join(f'<td>{v}</td>' for v in record)+'<td>1</td></tr>' for pid, name, versus, record in part['matrix'])
        summary = archive.page('/rounds_schedule2.php', f'<table><caption><button onclick="loadSchedule(\'{group}\')">x</button></caption>'
                               f'<tr><th data-playerid="21"></th><th data-playerid="22"></th><th data-playerid="23"></th></tr>{lines}</table>', {'event': event})
        roster = archive.page('/tournament_players.php', part['roster'], {'event': event})
        day_key = archive.page(f'/event_schedule.php?event={event}&date={day}', {'data': [part['day']]}, cited=False)
        ident = 'ttscore-game-'+game
        return ident, {'event': event, 'kind': 'singles', 'basis': 'groups', 'fixture': '', 'raw': '11:7|9:11|0:0|11:7|13:11', 'source_key': source,
                       'summary': summary, 'roster': roster, 'day_key': day_key, 'category_id': '5', 'pair': ['21', '22'], 'group': group,
                       'row': {'id': ident, 'event_id': 'ttscore-'+event, 'phase': 'groups', 'category': 'Men', 'round': '4', 'date': day,
                               'source_id': source, 'source_url': f'{BASE}/rounds_schedule2.php?group={group}&customer=24', 'score1': '3', 'score2': '1',
                               'games': '11:7|9:11|11:7|13:11', 'best_of': '5', 'status': 'completed', 'player1_id': 'httf-901', 'player2_id': 'httf-902',
                               'winner_id': 'httf-901', 'club1_id': CLUBS[0], 'club2_id': CLUBS[1]}, **part['entry']}

    def team_entry(self, archive, n, kind='singles', edit=None):
        event, game, row, day = str(200+n), str(2000+n), str(5000+n), f'2021-03-{n:02}'
        double = kind == 'doubles'
        gap = rubber(row, HOME, AWAY, '5:11|0:0|7:11|8:11', '0-3', partners=(HOME2, AWAY2) if double else None, position=('AD', 'BD') if double else ('A1', 'B1'))
        part = {'lines': [rubber(str(6000+n), HOME2, AWAY2, '11:5|11:5|11:5', '3-0', position=('A2', 'B2')), gap], 'clubs': ('Club A', 'Club B'),
                'phase': 'knockout', 'entry': {}}
        if edit:
            edit(part)
        archive.event(event)
        source, sheet = archive.fixture(event, game, day, part['lines'], clubs=part['clubs'], phase=part['phase'], round_='2',
                                        scope='leagues' if n % 2 else 'team_tournaments', shown=part.get('shown'))
        ident = 'ttscore-team-game-'+row
        expected = {'id': ident, 'event_id': 'ttscore-'+event, 'date': day, 'player1_id': 'httf-901', 'player2_id': 'httf-902', 'status': 'completed',
                    'score1': '0', 'score2': '3', 'games': '5:11|7:11|8:11', 'best_of': '5', 'round': '2', 'category': 'Men', 'phase': 'knockout',
                    'fixture_id': 'ttscore-game-'+game, 'source_id': sheet, 'source_url': f'{BASE}/game-team.php?game={game}&customer=24',
                    **({'partner1_id': 'httf-903', 'partner2_id': 'httf-904', 'winner_side': '2', 'identity_status': 'resolved_members',
                        'side1_name': 'ALPHA A / GAMMA A', 'side2_name': 'BETA A / DELTA A'} if double else
                       {'winner_id': 'httf-902', 'club1_id': CLUBS[0], 'club2_id': CLUBS[1]})}
        return ident, {'event': event, 'kind': kind, 'basis': 'team', 'fixture': game, 'raw': '5:11|0:0|7:11|8:11', 'source_key': sheet, 'summary': source,
                       'roster': '', 'day_key': '', 'row': expected, **part['entry']}

    def prepare(self, group=None, team=None, base=None, short=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        archive = Archive(tmp.name)
        archive.event('9')
        archive.single('9', 'ttscore-game-1', HOME[1], AWAY[1], '2019-01-01')
        for _, who in (HOME, AWAY, HOME2, AWAY2):
            archive.player(who)
        count = 2 if short else 13
        entries = [self.group_entry(archive, n, group if n == 1 else None) for n in range(1, count)]
        entries += [self.team_entry(archive, n, edit=team if n == 1 else None) for n in range(1, count)]
        entries.append(self.team_entry(archive, 20, 'doubles'))
        # A double published elsewhere, so that the table has every column a double can have.
        archive.event('300')
        archive.fixture('300', '4000', '2021-04-01', [rubber('4001', HOME, AWAY, '11:1|11:1|11:1', '3-0', partners=(HOME2, AWAY2))])
        archive.review = {'reviewed': '2026-12-14', 'entries': dict(entries)}
        keys = {entry[k] for _, entry in entries for k in ('source_key', 'summary', 'roster', 'day_key') if entry[k]}
        archive.review['evidence'] = {key: archive.sha(key) for key in sorted(keys)}
        if base:
            base(archive)
        archive.export()
        return archive

    def recover(self, archive):
        with archive.pin(gaps, archive.review, sha='REVIEW_SHA'):
            archive.recover(gaps)

    def test_the_reviewed_results_join_the_archive_without_the_empty_game(self):
        archive = self.prepare()
        self.recover(archive)
        for kind, size in (('matches', 24), ('doubles', 1)):
            before, after = archive.rows(kind, archive.base), archive.rows(kind)
            self.assertEqual({ident: after[ident] for ident in before}, before, 'nothing published before is changed')
            added = {ident: row for ident, row in after.items() if ident not in before}
            self.assertEqual(len(added), size)
            self.assertEqual(added, {ident: archive.review['entries'][ident]['row'] for ident in added})
        coverage = archive.after()
        self.assertEqual([coverage['events'][event]['singles'] for event in ('101', '201')], [1, 2])
        self.assertEqual((coverage['events']['220']['doubles'], coverage['team_tournaments']['220']['doubles_imported']), (1, 1))
        self.assertEqual(coverage['leagues']['201'], {'singles_imported': 2, 'doubles_imported': 0, 'excluded_rows': 0, 'review_rows': 0})
        self.assertEqual(coverage['reviewed_score_gaps'], archive.review)
        archive.base, archive.out = archive.out, archive.root/'again'
        with self.assertRaisesRegex(gaps.DataError, 'Already applied'):
            self.recover(archive)

    def refused(self, cases, side):
        for name, edit, said in cases:
            with self.subTest(name), self.assertRaisesRegex(gaps.DataError, said):
                archive = self.prepare(**{side: edit}, short=True)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_a_group_game_is_taken_only_as_the_group_table_the_roster_and_the_day_confirm_it(self):
        def cell(n, value):
            return lambda p: p['cells'].__setitem__(n, value)
        self.refused((
            ('another score', cell(4, '11-7 9-11 0-0 11-7 13-15'), 'Changed group score'),
            ('another set in the table', lambda p: p['matrix'][0][2].__setitem__(1, '3-2'), 'Matrix does not confirm'),
            ('totals that do not add up', lambda p: p['matrix'][0][3].__setitem__(0, 1), 'Group records do not reconcile'),
            ('a line less in the table', lambda p: p['matrix'].pop(), 'Expected one matrix player'),
            ('another name in the table', lambda p: p['matrix'].__setitem__(0, ('21', 'SIGMA A.', ['', '3-1', '3-0'], [2, 0, 4])), 'Wrong group names'),
            ('another time', lambda p: p['day']['games'].update(Time='11:00'), 'Calendar mismatch'),
            ('another day', lambda p: p['day']['games'].update(Date='2020-03-09'), 'Calendar mismatch'),
            ('another number that day', lambda p: p['day']['games'].update(AA=9), 'Calendar mismatch'),
            ('a line of the table cut short', lambda p: p['matrix'][0][2].pop(), 'Matrix does not confirm'),
            ('another competition', lambda p: p['roster'][0].update(EventID='9'), 'Registration mismatch'),
            ('another table number', lambda p: p['day']['games'].update(Table='7'), 'Calendar mismatch'),
            ('not on that day', lambda p: p['day']['games'].update(ID='1'), 'Expected one daily record'),
            ('another registration', lambda p: p['roster'][0].update(AM='999'), 'Registration mismatch'),
            ('no registration', lambda p: (p['roster'][0].update(AM='0'), p['day']['homep'].update(AM='0')), 'Registration mismatch'),
            ('another category', lambda p: p['roster'][1].update(CategoryID='6'), 'Registration mismatch'),
            ('a team', lambda p: p['roster'][1].update(Team='1'), 'Registration mismatch'),
            ('nobody of that number', lambda p: p['roster'].pop(), 'Expected one participant'),
            ('an athlete the archive has never seen', lambda p: (p['roster'][0].update(AM='999'), p['day']['homep'].update(AM='999')), 'Unreviewed result')), 'group')

    def test_a_team_rubber_is_taken_only_when_the_whole_sheet_reconciles(self):
        def line(n, **values):
            return lambda p: p['lines'][n]['team_games'].update(values)
        self.refused((
            ('another score', line(1, **{'4A': '12', '4H': '10'}), 'Changed raw team score'),
            ('a walkover', lambda p: p.update(shown={4: 'W.O'}), 'Unexpected fixture'), ('another round', lambda p: p.update(shown={0: '9'}), 'Unexpected fixture'),
            ('another total shown', lambda p: p.update(shown={5: '2 - 0'}), 'Official total mismatch'),
            ('a position played by two', lambda p: p['lines'][0]['team_games'].update(Home_player='A1'), 'Position conflict'),
            ('another rubber left out', lambda p: p['lines'].append(rubber('7777', HOME2, AWAY, '11:5|0:0|11:5|11:5', '3-0', position=('A2', 'B1'))), 'Sheet not reconciled'),
            ('no other rubber', lambda p: p['lines'].pop(0), 'Inconsistent team category'),
            ('another phase', lambda p: p.update(phase='groups'), 'Inconsistent team category'),
            ('another athlete', lambda p: p['lines'][1].update(homep_1=HOME2[1]), 'Unreviewed result')), 'team')

    def test_an_archive_evidence_or_review_other_than_the_reviewed_one_is_refused(self):
        def entry(archive, basis):
            return next((ident, e) for ident, e in archive.review['entries'].items() if e['basis'] == basis)

        def event(basis, **values):
            return lambda a: a.coverage['events'][entry(a, basis)[1]['event']].update(values)

        def held(archive):
            ident, e = entry(archive, 'groups')
            archive.single(e['event'], ident, HOME[1], HOME2[1], '2020-03-01')

        def played(archive):
            archive.single('9', 'ttscore-game-2', AWAY[1], HOME[1], '2020-03-01')

        def scope(**values):
            return lambda a: a.coverage['leagues'][entry(a, 'team')[1]['event']].update(values)

        def fixture(**values):
            return lambda a: a.data['fixtures']['ttscore-game-2001'].update(values)

        def sha(archive):
            archive.review['evidence'][entry(archive, 'team')[1]['source_key']] = '0'*64

        def cited_otherwise(archive):
            archive.requests[entry(archive, 'team')[1]['source_key']]['sha256'] = '0'*64

        def uncited(path, day=False):
            def change(archive):
                key = archive.page(path, 'x', cited=False)
                archive.review['evidence'][key] = archive.sha(key)
                if day:
                    del archive.review['evidence'][entry(archive, 'groups')[1]['day_key']]
                    entry(archive, 'groups')[1]['day_key'] = key
            return change

        def unknown_page(archive):
            key = archive.page('/rounds_schedule2.php?group=1&customer=24', 'x', cited=False)
            archive.review['evidence'][key] = archive.sha(key)
        for name, base, said in (
                ('a third of the review', None, 'Wrong scope'), ('a changed page', sha, 'Changed live evidence'),
                ('a page the archive cites otherwise', cited_otherwise, 'no longer agrees'), ('a page of no known kind', unknown_page, 'Unrecognized new source'),
                ('a schedule in place of a day', uncited('/rounds_schedule2.php?group=1&customer=24', day=True), 'Unrecognized new source'),
                ('a day no entry names', uncited('/event_schedule.php?event=1&date=2020-01-01'), 'Unrecognized new source'),
                ('a result under another name', lambda a: a.rename(entry(a, 'groups')[0]), 'Unreviewed result'),
                ('no row under review', scope(review_rows=0), 'No team exclusion'), ('a team match not finished', fixture(status='scheduled'), 'Fixture mismatch'),
                ('a team match of another competition', lambda a: entry(a, 'team')[1]['row'].update(event_id='ttscore-9'), 'Fixture mismatch'),
                ('an open competition', event('groups', scope='available_results'), 'Open event'), ('one read up to a date', event('groups', snapshot_date='2020-03-02'), 'Open event'),
                ('a result already held', held, 'Already present'), ('the pair met that day already', played, 'Possible duplicate'),
                ('no issue on record', lambda a: a.coverage['issues'].clear(), 'Expected one prior issue'),
                ('another issue', lambda a: a.coverage['issues'][0].update(reason='walkover'), 'Different issue'),
                ('another count', event('groups', singles=4), 'Stale coverage'), ('no row left out', scope(excluded_rows=0), 'No team exclusion'),
                ('another fixture score', fixture(home_score='2'), 'Official total mismatch'), ('a fixture from another page', fixture(source_id=None), 'Fixture mismatch')):
            with self.subTest(name), self.assertRaisesRegex(gaps.DataError, said):
                archive = self.prepare(base=base, short=True)
                self.recover(archive)
            self.assertFalse(archive.out.exists())
        stranger = {'player1_id': 'httf-999', 'winner_id': 'httf-999'}
        archive = self.prepare(group=lambda p: (p['roster'][0].update(AM='999'), p['day']['homep'].update(AM='999')),
                               base=lambda a: entry(a, 'groups')[1]['row'].update(stranger), short=True)
        with self.assertRaisesRegex(gaps.DataError, 'unknown identity'):  # reviewed, but the archive has no such athlete
            self.recover(archive)
        local = {'player2_id': 'ttscore-local-201-12', 'winner_id': 'ttscore-local-201-12'}
        archive = self.prepare(team=lambda p: p['lines'][1].update(awayp_1=person('', 'NOBODY')), short=True,
                               base=lambda a: (a.importer.player('', 'NOBODY A', '201-12', a.listing), entry(a, 'team')[1]['row'].update(local)))
        with self.assertRaisesRegex(gaps.DataError, 'unknown identity'):  # known here, but by no federation number
            self.recover(archive)
        archive = self.prepare(short=True)
        with archive.pin(gaps, archive.review, sha='REVIEW_SHA'):
            (archive.root/'review.json').write_text('{}')
            with self.assertRaisesRegex(gaps.DataError, 'Review changed'):
                archive.recover(gaps)
