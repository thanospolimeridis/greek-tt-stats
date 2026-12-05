"""The no-loss check: what an earlier release published is never lost or changed (real Git, in throwaway repositories)."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_no_loss  # noqa: E402

QUIET = ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'tag.gpgSign=false', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid']
COLUMNS = {
    'matches': ['id', 'event_id', 'date', 'player1_id', 'player2_id', 'status', 'score1', 'score2'],
    'doubles': ['id', 'event_id', 'date', 'side1_name', 'side2_name', 'winner_side', 'status', 'score1', 'score2', 'games', 'source_url'],
    'fixtures': ['id', 'event_id', 'home_club_id', 'away_club_id', 'status', 'home_score', 'away_score'],
    'players': ['id', 'name', 'aliases'], 'clubs': ['id', 'name'], 'events': ['id', 'name', 'season', 'source_url', 'end_date'],
    'rankings': ['id', 'player_id', 'category', 'date', 'rank', 'source_url'],
}
HISTORY = ['id', 'player_id', 'category', 'date', 'rank', 'source_url', 'club_id', 'points', 'source_id']


def ranking(player, category, date, rank, source='latest'):
    return {'id': f'r-{category}-{date}-{player}', 'player_id': player, 'category': category, 'date': date, 'rank': str(rank),
            'source_url': 'u', 'club_id': '', 'points': '1', 'source_id': source}


class Archive:
    """A repository holding the published inputs, released as v1.0.0."""

    def __init__(self, root):
        self.root = root
        subprocess.run(['git', 'init', '-q', '-b', 'develop', str(root)], check=True)
        self.tables = {
            'matches': [{'id': 'm1', 'event_id': 'e1', 'date': '2026-11-14', 'player1_id': 'p1', 'player2_id': 'p2', 'status': 'completed', 'score1': '3', 'score2': '1'},
                        {'id': 'm2', 'event_id': 'e1', 'date': '2026-11-21', 'player1_id': 'p1', 'player2_id': 'p2', 'status': 'completed', 'score1': '0', 'score2': '3'}],
            'doubles': [], 'fixtures': [{'id': 'f1', 'event_id': 'e2', 'home_club_id': 'c1', 'away_club_id': 'c2', 'status': 'completed', 'home_score': '4', 'away_score': '1'}],
            'players': [{'id': 'p1', 'name': 'One', 'aliases': ''}, {'id': 'p2', 'name': 'Two', 'aliases': ''}],
            'clubs': [{'id': 'c1', 'name': 'Club A'}, {'id': 'c2', 'name': 'Club B'}],
            'events': [{'id': 'e1', 'name': 'Open', 'season': '2026-27', 'source_url': 'u', 'end_date': '2026-11-22'},
                       {'id': 'e2', 'name': 'League', 'season': '2026-27', 'source_url': 'u', 'end_date': '2027-02-28'}],
            'rankings': [{'id': 'b1', 'player_id': 'p1', 'category': 'Men', 'date': '2026-08-01', 'rank': '1', 'source_url': 'u'}],
        }
        self.history = [ranking('p1', 'Men', '2026-10-01', 1, 'dated'), ranking('p2', 'Men', '2026-10-01', 2, 'dated'),
                        *[ranking(f'p{n}', 'Men', '2026-10-30', n) for n in range(1, 21)]]
        self.standings = [{'id': 's1', 'event_id': 'e2', 'group_id': '77', 'slot': '1'}, {'id': 's2', 'event_id': 'e2', 'group_id': '78', 'slot': '1'}]
        self.accepted = []
        self.write()
        self.commit('Release 1.0.0', tag='v1.0.0')

    def write(self):
        for kind, rows in self.tables.items():
            self.put(f'imports/{kind}.csv', COLUMNS[kind], rows)
        (self.root/'imports'/'provenance.json').write_text('{}\n')
        shards = {}
        for row in self.history:
            shards.setdefault(row['date'][:4], []).append(row)
        for path in (self.root/'imports'/'ranking-history').glob('rankings-*.csv'):
            path.unlink()
        for year, rows in shards.items():
            self.put(f'imports/ranking-history/rankings-{year}.csv', HISTORY, rows)
        (self.root/'imports'/'ranking-history'/'provenance.json').write_text('{}\n')
        self.put('imports/standings/standings.csv', ['id', 'event_id', 'group_id', 'slot'], self.standings)
        (self.root/'data').mkdir(exist_ok=True)
        (self.root/'data'/'accepted-source-changes.json').write_text(json.dumps({'version': 1, 'records': [{'id': i} for i in self.accepted]}))

    def put(self, path, columns, rows):
        target = self.root/path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def commit(self, message, tag=None):
        subprocess.run(['git', *QUIET, 'add', '-A'], cwd=self.root, check=True)
        subprocess.run(['git', *QUIET, 'commit', '-q', '-m', message], cwd=self.root, check=True)
        if tag:
            subprocess.run(['git', *QUIET, 'tag', '-a', tag, '-m', message], cwd=self.root, check=True)

    def check(self, base='v1.0.0', head=None):
        return check_no_loss.compare(check_no_loss.State(base, self.root), check_no_loss.State(head, self.root))


class CompareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archive = Archive(Path(tmp.name))

    def change(self, edit):
        edit(self.archive)
        self.archive.write()
        return self.archive.check()

    def test_a_refresh_that_only_adds_passes(self):
        def grow(a):
            a.tables['matches'].append({'id': 'm3', 'event_id': 'e1', 'date': '2026-11-28', 'player1_id': 'p2', 'player2_id': 'p1', 'status': 'completed', 'score1': '3', 'score2': '0'})
            a.tables['players'][0]['aliases'] = 'Ena'
            a.tables['events'][1]['end_date'] = '2027-03-07'  # the listing changed a date
            a.history += [ranking('p1', 'Men', '2026-11-30', 1), ranking('p2', 'Men', '2026-11-30', 2)]
            a.standings.append({'id': 's3', 'event_id': 'e2', 'group_id': '79', 'slot': '1'})
        self.assertEqual(self.change(grow), [])

    def test_a_result_that_is_removed_or_changed_is_refused_unless_it_was_accepted(self):
        def lose(a):
            del a.tables['matches'][0]
            a.tables['fixtures'][0]['home_score'] = '3'
        self.assertEqual(self.change(lose), ['matches: m1 was removed', 'fixtures: f1 changed (home_score)'])
        self.archive.accepted = ['m1', 'f1']
        self.archive.write()
        self.assertEqual(self.archive.check(), [], 'a reviewer let exactly these follow the source')

    def test_an_athlete_a_club_or_a_competition_is_never_removed_and_keeps_its_name(self):
        def lose(a):
            a.tables['players'][1]['name'] = 'Another'
            del a.tables['clubs'][1]
            del a.tables['events'][0]
            a.accepted = ['p2', 'c2', 'e1']  # the accepted list is for results only
        self.assertEqual(self.change(lose), ['players: p2 changed its name', 'clubs: c2 was removed', 'events: e1 was removed'])

    def test_the_collectors_own_ranking_lists_never_change(self):
        self.assertEqual(self.change(lambda a: a.tables['rankings'][0].update(rank='2')), ['rankings: b1 changed'])

    def test_a_ranking_list_a_newer_one_replaced_is_frozen_but_may_be_cited_again(self):
        def recite(a):
            for row in a.history:
                if row['date'] == '2026-10-01':
                    row['source_id'] = 'dated-again'
        self.assertEqual(self.change(recite), [])
        def alter(a):
            a.history[0]['rank'] = '5'
        self.assertEqual(self.change(alter), ['ranking history: the Men list of 2026-10-01, which a newer list has replaced, changed (1 row(s))'])

    def test_the_newest_ranking_list_may_change_but_not_lose_more_than_a_tenth(self):
        def live(a):
            a.history = [r for r in a.history if r['player_id'] not in ('p19', 'p20')]  # 2 of 20
            for row in a.history:
                if row['date'] == '2026-10-30':
                    row['rank'] = str(int(row['rank'])+1)
            a.history.append(ranking('p99', 'Men', '2026-10-30', 30))
        self.assertEqual(self.change(live), [])
        def collapse(a):
            a.history = [r for r in a.history if r['date'] != '2026-10-30' or int(r['player_id'][1:]) <= 15]
        self.assertEqual(self.change(collapse), ['ranking history: the Men list of 2026-10-30 lost 5 of its 20 athletes'])
        def vanish(a):
            a.history = [r for r in a.history if r['date'] != '2026-10-30']
        self.assertEqual(self.change(vanish), ['ranking history: the Men list of 2026-10-30 was removed'])

    def test_a_league_table_never_disappears(self):
        self.assertEqual(self.change(lambda a: a.standings.pop()), ['standings: the table of e2, group 78, was removed'])

    def test_a_committed_state_is_compared_like_the_working_tree(self):
        self.change(lambda a: a.tables['matches'].pop())
        self.archive.commit('Refresh results through 2026-12-06: lost one')
        self.assertEqual(self.archive.check(head='HEAD'), ['matches: m2 was removed'])

    def test_the_base_is_the_last_release_before_the_state_checked(self):
        root = self.archive.root
        self.assertEqual(check_no_loss.last_release(root=root, own=True), 'v1.0.0', 'uncommitted changes on a release are compared with it')
        self.assertEqual(check_no_loss.last_release(root=root), 'v1.0.0', 'the first release has nothing older to be compared with')
        self.archive.tables['matches'].append(dict(self.archive.tables['matches'][0], id='m9'))
        self.archive.write()
        self.archive.commit('Release 1.0.1', tag='v1.0.1')
        self.assertEqual(check_no_loss.last_release(root=root), 'v1.0.0', 'the deploy of v1.0.1 is compared with v1.0.0')
        (root/'notes.txt').write_text('x')
        self.archive.commit('Add notes')
        self.assertEqual(check_no_loss.last_release(root=root), 'v1.0.1')

    def test_without_any_release_the_check_cannot_be_made(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            (Path(tmp)/'x').write_text('x')
            subprocess.run(['git', *QUIET, 'add', '-A'], cwd=tmp, check=True)
            subprocess.run(['git', *QUIET, 'commit', '-q', '-m', 'start'], cwd=tmp, check=True)
            with self.assertRaisesRegex(check_no_loss.Unavailable, 'no release before HEAD was found; fetch the tags'):
                check_no_loss.last_release(root=Path(tmp))

    def test_a_base_without_an_archive_cannot_be_compared(self):
        with self.assertRaisesRegex(check_no_loss.Unavailable, 'holds no published archive'):
            check_no_loss.compare(check_no_loss.State('v1.0.0', self.archive.root/'missing'), check_no_loss.State(None, self.archive.root))


class CommandTests(unittest.TestCase):
    def test_the_command_says_what_was_lost_and_fails(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(check_no_loss, 'ROOT', Path(tmp)):
            archive = Archive(Path(tmp))
            with patch.object(sys, 'argv', ['check_no_loss.py']), patch('builtins.print'):
                check_no_loss.main()  # nothing changed: no exit
            del archive.tables['matches'][0]
            archive.write()
            with patch.object(sys, 'argv', ['check_no_loss.py']), patch('builtins.print') as said, self.assertRaises(SystemExit) as ended:
                check_no_loss.main()
            self.assertEqual(ended.exception.code, 1)
            self.assertIn('matches: m1 was removed', ' '.join(str(c) for c in said.call_args_list))
            with patch.object(sys, 'argv', ['check_no_loss.py', '--base', 'v9.9.9']), patch('builtins.print'), self.assertRaises(SystemExit) as ended:
                check_no_loss.main()
            self.assertEqual(ended.exception.code, 2, 'a comparison that cannot be made is not a pass')

    def test_the_real_archive_has_lost_nothing_since_its_last_release(self):
        root = check_no_loss.ROOT
        if not subprocess.run(['git', 'tag', '--list', 'v*'], cwd=root, capture_output=True, text=True).stdout.strip():
            self.skipTest('no release tags in this clone')
        dirty = bool(subprocess.run(['git', 'status', '--porcelain', '--', 'imports'], cwd=root, capture_output=True, text=True).stdout.strip())
        base = check_no_loss.last_release(root=root, own=dirty)
        self.assertEqual(check_no_loss.compare(check_no_loss.State(base, root), check_no_loss.State(None, root)), [])


if __name__ == '__main__':
    unittest.main()
