import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the shared fixtures
import recover_team_results as imp  # noqa: E402
from import_csv import DataError  # noqa: E402
from offline_recovery import Archive, person, rubber, unused  # noqa: E402
from ttscore import BASE, digest  # noqa: E402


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


H = {n: (str(n), person(900+n, name)) for n, name in ((1, 'ALPHA'), (2, 'GAMMA'), (3, 'KAPPA'))}
A = {n: (str(50+n), person(950+n, name)) for n, name in ((1, 'BETA'), (2, 'DELTA'), (3, 'LAMBDA'))}
CLUBS = ['club-name-'+digest(name.encode())[:16] for name in ('Club A', 'Club B')]
SOUND = '11:5|11:5|11:5'


class TeamResultRunTests(unittest.TestCase):
    """The whole recovery on a synthetic archive with the four reviewed kinds of slip: a surplus game, a stray
    partner, a game written the wrong way round and a partner entered twice. The row numbers are the review's."""

    def sheets(self):
        won = lambda row, home, away, **more: rubber(row, home, away, SOUND, '3-0', **more)  # noqa: E731
        home2, home1 = ('12354', person(921, 'SIGMA')), ('12353', person(27684, 'OMEGA'))  # the script names the partner by number
        stray = ('15340', person(931, 'THETA'))
        turn = [won('109875', H[1], A[1]), won('109876', H[2], A[2]), won('109877', H[3], A[3]), won('109878', H[1], A[2]), won('109879', H[3], A[1])]
        turn.append(rubber('109880', H[2], A[3], '9:11|6:11|11:6|11:8|12:10', '3-2', partners=(stray, ('-1', {})), position=('A2', 'B3')))
        turn.append(won('109881', stray, A[1], partners=(H[1], A[2])))
        return {
            '105517': dict(event='701', game='220820', raw='11:5|11:4|11:5|0:11', declared='3-0', games='11:5|11:4|11:5', score=('3', '0'), kind='singles',
                           issue='set_totals_disagree', players=('httf-901', 'httf-951'), scope='leagues',
                           lines=[won('1', H[2], A[2]), rubber('105517', H[1], A[1], '11:5|11:4|11:5|0:11', '3-0'), unused('2')]),
            '112198': dict(event='772', game='241451', raw='12:10|14:12|9:11|11:8|11:6', declared='3-1', games='12:10|12:14|9:11|11:8|11:6', score=('3', '2'), kind='singles',
                           issue='set_totals_disagree', players=('httf-901', 'httf-951'), report='https://www.novasports.gr/x',
                           lines=[won('11', H[2], A[2]), won('12', H[3], A[3]), won('13', H[1], A[2]), rubber('112198', H[1], A[1], '12:10|14:12|9:11|11:8|11:6', '3-1')]),
            '109880': dict(event='760', game='239262', raw='9:11|6:11|11:6|11:8|12:10', declared='3-2', games='9:11|6:11|11:6|11:8|12:10', score=('3', '2'), kind='singles',
                           issue='missing_doubles_partner', players=('httf-902', 'httf-953'), lines=turn),
            '99953': dict(event='668', game='214854', raw='11:6|11:4|11:8', declared='3-0', games='11:6|11:4|11:8', score=('3', '0'), kind='doubles',
                          issue='duplicate_doubles_members', players=('httf-921', 'httf-951', 'httf-27684', 'httf-952'),
                          lines=[won('21', home1, A[1]), won('22', home2, A[2]),
                                 rubber('99953', home2, A[1], '11:6|11:4|11:8', '3-0', partners=(home2, A[2]), position=('AD', 'BD'))],
                          options={'team_games.Home': [{'value': ''}, {'value': '12353'}, {'value': '12354'}]})}

    def prepare(self, edit=None, base=None, only=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        archive = Archive(tmp.name)
        sheets = self.sheets()
        if edit:
            edit(sheets)
        archive.review = {'reviewed': '2026-12-15', 'entries': {}, 'evidence': {}}
        for n, (row, s) in enumerate(sheets.items(), 1):
            if only and row not in only:
                continue
            day = f'2025-03-0{n}'
            archive.event(s['event'])
            source, sheet = archive.fixture(s['event'], s['game'], day, s['lines'], scope=s.get('scope', 'team_tournaments'), round_='2', options=s.get('options'),
                                            shown=s.get('shown'))
            ident, p = 'ttscore-team-game-'+row, s['players']
            who = ({'partner1_id': p[2], 'partner2_id': p[3], 'winner_side': '1', 'identity_status': 'resolved_members', 'side1_name': 'SIGMA A / OMEGA A',
                    'side2_name': 'BETA A / DELTA A'} if s['kind'] == 'doubles' else {'winner_id': p[0], 'club1_id': CLUBS[0], 'club2_id': CLUBS[1]})
            archive.review['entries'][ident] = {
                'event': s['event'], 'fixture': s['game'], 'kind': s['kind'], 'raw': s['raw'], 'declared': s['declared'], 'issue': s['issue'],
                'report': s.get('report', ''), 'summary': source, 'source_key': sheet,
                'row': {'id': ident, 'event_id': 'ttscore-'+s['event'], 'date': day, 'player1_id': p[0], 'player2_id': p[1], **who, 'status': 'completed',
                        'score1': s['score'][0], 'score2': s['score'][1], 'games': s['games'], 'best_of': '5', 'round': '2', 'category': 'Men', 'phase': 'groups',
                        'fixture_id': 'ttscore-game-'+s['game'], 'source_id': sheet, 'source_url': f"{BASE}/game-team.php?game={s['game']}&customer=24"}}
            archive.review['evidence'].update({key: archive.sha(key) for key in (source, sheet)})
        for _, who in (*H.values(), *A.values(), ('', person(27684, 'OMEGA'))):
            archive.player(who)
        if base:
            base(archive)
        archive.export()
        return archive

    def recover(self, archive):
        with archive.pin(imp, archive.review):
            archive.recover(imp)

    def test_the_four_reviewed_results_join_the_archive(self):
        archive = self.prepare()
        self.recover(archive)
        added = {}
        for kind in ('matches', 'doubles'):
            before, after = archive.rows(kind, archive.base), archive.rows(kind)
            self.assertEqual({ident: after[ident] for ident in before}, before, 'nothing published before is changed')
            added.update({ident: row for ident, row in after.items() if ident not in before})
        self.assertEqual(added, {ident: entry['row'] for ident, entry in archive.review['entries'].items()})
        coverage = archive.after()
        self.assertEqual(coverage['leagues']['701'], {'singles_imported': 2, 'doubles_imported': 0, 'excluded_rows': 0, 'review_rows': 0})
        self.assertEqual(coverage['team_tournaments']['668'], {'singles_imported': 2, 'doubles_imported': 1, 'excluded_rows': 0, 'review_rows': 0})
        self.assertEqual((coverage['events']['760']['singles'], coverage['events']['760']['doubles']), (6, 1))
        self.assertEqual(coverage['reviewed_team_results'], archive.review)
        archive.base, archive.out = archive.out, archive.root/'again'
        with self.assertRaisesRegex(DataError, 'Already staged'):
            self.recover(archive)

    def test_a_sheet_that_could_be_read_another_way_is_left_alone(self):
        def line(row, n, **values):
            return lambda s: s[row]['lines'][n]['team_games'].update(values)

        def person_of(row, n, side, who):
            return lambda s: s[row]['lines'][n].update({side: who})

        def surplus_first(sheets):
            sheets['105517'].update(raw='0:11|11:5|11:4|11:5')
            sheets['105517']['lines'][1] = rubber('105517', H[1], A[1], '0:11|11:5|11:4|11:5', '3-0')

        def surplus_won(sheets):
            sheets['105517'].update(raw='11:5|11:4|11:5|11:9')
            sheets['105517']['lines'][1] = rubber('105517', H[1], A[1], '11:5|11:4|11:5|11:9', '3-0')

        def no_report(sheets):
            sheets['112198'].update(report='https://example.org/x')
        def at(row, n, line_):
            return lambda s: s[row]['lines'].insert(n, line_)

        def swapped(sheets):
            lines = sheets['109880']['lines']
            lines[4], lines[5] = lines[5], lines[4]

        def score(row, n, points, declared):
            def change(sheets):
                old = sheets[row]['lines'][n]
                sheets[row].update(raw=points, declared=declared)
                old['team_games'].update(rubber(row, H[1], A[1], points, declared)['team_games'])
            return change

        def stranger(sheets):
            sheets['105517']['lines'][1].update(homep_1=person(999, 'NOBODY'))
            sheets['105517'].update(players=('httf-999', 'httf-951'))
        for name, edit, said in (
                ('a walkover', lambda s: s['105517'].update(shown={4: 'W.O'}), 'schedule or total changed'),
                ('another round shown', lambda s: s['105517'].update(shown={0: '9'}), 'schedule or total changed'),
                ('another day shown', lambda s: s['105517'].update(shown={1: '25-03-09 / 10:00'}), 'schedule or total changed'),
                ('a surplus game with points', score('105517', 1, '11:5|11:4|11:5|5:11', '3-0'), 'Ambiguous surplus'),
                ('a surplus game that is not surplus', score('105517', 1, '11:5|11:4|5:11|0:11', '3-0'), 'Ambiguous surplus'),
                ('a rubber before the double', at('99953', 2, unused('24')), 'Ambiguous partner'), ('not the double', line('99953', 2, Home_player='A1'), 'Ambiguous partner'),
                ('the partner in the second single', line('99953', 1, Home='12353', Winner='12353'), 'Ambiguous partner'),
                ('someone else in the opening single', line('99953', 0, Home='12354', Winner='12354'), 'Ambiguous partner'),
                ('another place in the sheet', swapped, 'Unexpected rotation'), ('an eighth line', at('109880', 7, unused('109882')), 'Unexpected rotation'),
                ('another second single', line('109880', 1, Home='77', Winner='77'), 'Unexpected rotation'),
                ('another third single', line('109880', 2, Away='77'), 'Unexpected rotation'), ('another mark for no partner', line('109880', 5, Away_2='0'), 'Unexpected rotation'),
                ('another last line', line('109880', 6, ID='109882'), 'Unexpected rotation'), ('a single to end with', line('109880', 6, Home_2='-1', Away_2='-1'), 'Unexpected rotation'),
                ('a rubber before the disputed one', at('112198', 0, unused('14')), 'Report conflict'),
                ('another declared score', score('112198', 3, '12:10|14:12|9:11|11:8|11:6', '3-0'), 'Report conflict'),
                ('another second game', score('112198', 3, '12:10|11:8|9:11|11:8|11:6', '3-1'), 'Report conflict'),
                ('a sixth game', score('112198', 3, '12:10|14:12|9:11|11:8|11:6|11:1', '3-1'), 'Report conflict'),
                ('an athlete the archive has never seen', stranger, 'unknown athlete'),
                ('another score', line('105517', 1, **{'1A': '6'}), 'Changed source result'),
                ('another total', line('112198', 3, Score='3-2'), 'Changed source result'),
                ('another winner', lambda s: s['105517']['lines'][1]['team_games'].update(Winner='51'), 'fixture_winner_disagrees'),
                ('the surplus game first', surplus_first, 'Ambiguous surplus'), ('a surplus game that was won', surplus_won, 'Ambiguous surplus'),
                ('a third possible partner', lambda s: s['99953']['options']['team_games.Home'].append({'value': '12355'}), 'Ambiguous partner'),
                ('another athlete in the opening single', person_of('99953', 0, 'homep_1', person(903, 'KAPPA')), 'Ambiguous partner'),
                ('another position', line('109880', 5, Away_player='B1'), 'Unexpected rotation'),
                ('another doubles partner', line('109880', 6, Home='15341', Winner='15341'), 'Unexpected rotation'),
                ('no report of the score', no_report, 'Report conflict'),
                ('another rubber left out', lambda s: s['105517']['lines'].append(rubber('3', H[2], A[1], '11:5|0:0|11:5|11:5', '3-0')), 'Sibling or score disagreement'),
                ('another athlete', person_of('105517', 1, 'homep_1', person(903, 'KAPPA')), 'Unreviewed result')):
            with self.subTest(name), self.assertRaisesRegex(DataError, said):
                archive = self.prepare(edit)
                self.recover(archive)
            self.assertFalse(archive.out.exists())

    def test_an_archive_evidence_or_review_other_than_the_reviewed_one_is_refused(self):
        def entry(archive):
            return archive.review['entries']['ttscore-team-game-105517']

        def event(**values):
            return lambda a: a.coverage['events']['701'].update(values)

        def sibling(**values):
            return lambda a: a.data['matches']['ttscore-team-game-1'].update(values)

        def extra(archive):
            archive.single('701', 'ttscore-team-game-777', H[3][1], A[3][1], '2025-03-01')
            archive.data['matches']['ttscore-team-game-777']['fixture_id'] = 'ttscore-game-220820'
        for name, base, said in (
                ('a changed page', lambda a: a.review['evidence'].update({entry(a)['source_key']: '0'*64}), 'Source changed'),
                ('a page the archive cites otherwise', lambda a: a.requests[entry(a)['source_key']].update(sha256='0'*64), 'Source changed'),
                ('an open competition', event(scope='available_results'), 'open event'), ('one read up to a date', event(snapshot_date='2025-03-01'), 'open event'),
                ('no issue on record', lambda a: a.coverage['issues'].clear(), 'Expected one prior issue'),
                ('another issue', lambda a: a.coverage['issues'][0].update(reason='walkover'), 'Different issue'),
                ('another count', event(singles=9), 'Stale coverage'),
                ('no row left out', lambda a: a.coverage['leagues']['701'].update(review_rows=0), 'Invalid scope'),
                ('the pair met that day already', lambda a: a.single('760', 'ttscore-game-5', A[1][1], H[1][1], '2025-03-01'), 'Duplicate or unknown'),
                ('another fixture date', lambda a: a.data['fixtures']['ttscore-game-220820'].update(date='2025-03-09'), 'Fixture changed'),
                ('another fixture score', lambda a: a.data['fixtures']['ttscore-game-220820'].update(home_score='1'), 'schedule or total changed'),
                ('a fixture from another page', lambda a: a.data['fixtures']['ttscore-game-220820'].update(source_id=None), 'Fixture changed'),
                ('a team match not finished', lambda a: a.data['fixtures']['ttscore-game-220820'].update(status='scheduled'), 'Fixture changed'),
                ('a team match of another competition', lambda a: entry(a)['row'].update(event_id='ttscore-772'), 'Fixture changed'),
                ('a result already held', lambda a: a.single('701', 'ttscore-team-game-105517', H[3][1], A[3][1], '2025-04-01'), 'Existing row'),
                ('the issue of another match', lambda a: a.coverage['issues'][0].update(game='1'), 'Different issue'),
                ('a result under another name', lambda a: a.rename('ttscore-team-game-105517'), 'Duplicate or unknown'),
                ('no row excluded', lambda a: a.coverage['leagues']['701'].update(excluded_rows=0), 'Invalid scope'),
                ('another athlete beside it', sibling(player2_id='httf-953'), 'Sibling or score disagreement'),
                ('another score beside it', sibling(games='11:5|11:5|11:6'), 'Sibling or score disagreement'),
                ('another round beside it', sibling(round='9'), 'Sibling or score disagreement'),
                ('a result the sheet does not have', extra, 'Incomplete fixture')):
            with self.subTest(name), self.assertRaisesRegex(DataError, said):
                archive = self.prepare(base=base)
                self.recover(archive)
            self.assertFalse(archive.out.exists())
        with self.assertRaisesRegex(DataError, 'Wrong scope'):
            self.recover(self.prepare(only={'105517'}))

    def test_an_athlete_known_here_by_no_federation_number_is_refused(self):
        def nameless(sheets):
            sheets['105517']['lines'][1].update(homep_1=person('', 'NOBODY'))
            sheets['105517'].update(players=('ttscore-local-701-1', 'httf-951'))
        with self.assertRaisesRegex(DataError, 'unknown athlete'):
            self.recover(self.prepare(nameless, base=lambda a: a.importer.player('', 'NOBODY A', '701-1', a.listing)))

    def test_a_partner_entered_twice_must_still_be_the_same_person_twice(self):
        sheet = self.sheets()['99953']
        entry = {'event': '668', 'raw': sheet['raw'], 'declared': '3-0', 'kind': 'doubles', 'row': {'id': 'ttscore-team-game-99953'}}
        data = {'data': sheet['lines'], 'options': sheet['options']}
        self.assertEqual(imp.corrected(entry, data)[1]['homep_2']['AM'], '27684')
        sheet['lines'][2]['homep_2'] = person(903, 'KAPPA')
        with self.assertRaisesRegex(DataError, 'Changed source result'):
            imp.corrected(entry, data)

    def test_it_writes_only_to_a_new_folder_outside_the_archive_and_its_evidence(self):
        archive = self.prepare(only={'105517'})
        (archive.root/'there').mkdir()
        for out in (archive.root/'there', archive.base, archive.base/'sub', archive.capture/'sub', imp.ROOT/'imports'/'sub'):
            archive.out = out
            with self.subTest(out.name), self.assertRaisesRegex(DataError, 'fresh staging'):
                self.recover(archive)
