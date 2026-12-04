"""The offline bracket cross-check: every outcome it can report (synthetic source only)."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import benchmark_brackets  # noqa: E402
from ttscore import BASE, SourceAccessError, digest  # noqa: E402

SEARCH = {'event': '8', 'customer': '24', 'getStats': '1', 'agecategoryid_ko': '1', 'series': '1'}
PLAYED = '11-8 7-11 12-14 11-13'  # what the compact notation -8,7,12,11 means when the lower player won


def store(cache, path, body, form=None):
    """Write one response into a cache folder the way Client records it; returns its key and manifest record."""
    request = {'url': BASE+path, 'method': 'POST' if form is not None else 'GET', 'form': form}
    key = digest(json.dumps(request, sort_keys=True).encode())
    data = body.encode('utf-8')
    record = {'request': request, 'retrieved_at': '2026-11-20T07:00:00+00:00', 'sha256': digest(data), 'bytes': len(data), 'status': 200}
    cache.mkdir(parents=True, exist_ok=True)
    (cache/f'{key}.body').write_bytes(data)
    (cache/f'{key}.json').write_text(json.dumps(record))
    return key, record


def side(player, won=False):
    return (f'<li class="game {"winner" if won else ""}"><div class="ko-position">'
            f'<a onclick="loadPlayer(24,8,{player})">P</a></div></li>')


def bracket(score='-8,7,12,11', winner=1, game='99', group='42'):
    """One knockout game between players 1 and 2, and the next column, which shows the winner's points in it."""
    return ('<div class="panel-contents"><ul class="koround">'+side('1', winner == 0)
            + f'<li data-gameid="{game}" data-groupid="{group}"><div class="game-info">21-12-18 / 12:00 / Table:1</div></li>'
            + side('2', winner == 1)+'</ul><ul class="koround"><div class="tournamentWinner ko-position">'
            + f'<a onclick="loadPlayer(24,8,{winner+1})">P</a><span>{score}</span></div></ul></div>')


def bye(game='98', group='41'):
    """Player 2 advances past an explicit BYE."""
    return ('<ul class="koround"><li><div class="ko-position ko-bye">BYE</div></li>'
            f'<li data-gameid="{game}" data-groupid="{group}"></li>'
            '<li class="winner"><div class="ko-position"><a onclick="loadPlayer(24,8,2)">P</a></div></li></ul>')


def undecided(game, group):
    """A second game of a group, with nobody placed in it yet."""
    return f'<ul class="koround"><li>-</li><li data-gameid="{game}" data-groupid="{group}"></li><li>-</li></ul>'


def detail(*games, discipline=0):
    """A match-detail page; games are (game id, points per game, sets) as the source prints them."""
    rows = ''.join(f'<tr id="game-{game}"><td>1</td><td>21-12-18 / 12:00</td><td>1</td><td>A - B</td><td>{points}</td><td>{sets}</td></tr>'
                   for game, points, sets in games)
    return f'<script>refreshScheduleTable({discipline})</script><table id="scheduleTable">{rows}</table>'


class Captured(unittest.TestCase):
    """A capture in a folder of its own: a cache and the manifest of what it holds. Nothing here may reach the network."""

    def setUp(self):
        for target in ('urllib.request.urlopen', 'urllib.request.OpenerDirector.open',
                       'urllib.robotparser.RobotFileParser.read', 'time.sleep'):
            guard = patch(target, side_effect=AssertionError(target+' must not be reached'))
            guard.start()
            self.addCleanup(guard.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cache, self.requests = self.root/'cache', {}
        self.put('/robots.txt', 'User-agent: *\nAllow: /\n')

    def put(self, path, body, form=None):
        key, record = store(self.cache, path, body, form)
        self.requests[key] = record
        return key

    def capture(self, page, details=None):
        """Capture one knockout search and the detail pages given by group; returns the key of the search."""
        for group, body in (details or {}).items():
            self.put(f'/rounds_schedule2.php?group={group}&customer=24', body)
        return self.put('/tournament_ko_games.php', page, SEARCH)


class CompareTests(Captured):
    def compared(self, mismatches=(), **counts):
        """Assert the whole report for a capture holding one bracket page with one group."""
        report = benchmark_brackets.compare({'requests': self.requests}, self.cache)
        self.assertEqual(report, {'counts': {'captured_source_requests': len(self.requests), 'bracket_pages': 1,
                                             'bracket_groups': 1, **counts}, 'mismatches': list(mismatches)})

    def test_requests_other_than_knockout_searches_are_counted_but_not_compared(self):
        self.put('/tournament_ko_games.php?series=1&event=8&customer=24', bracket())  # the page that offers the search
        self.put('/rounds_schedule2.php', bracket(), {'event': '8', 'customer': '24', 'getStats': '1'})  # a group search
        report = benchmark_brackets.compare({'requests': self.requests}, self.cache)
        self.assertEqual(report, {'counts': {'captured_source_requests': 3}, 'mismatches': []})

    def test_a_compact_result_equal_to_its_detail_page_is_an_exact_match(self):
        self.capture(bracket(), {'42': detail(('99', PLAYED, '1 - 3'))})
        self.compared(exact_matches=1)

    def test_a_detail_page_showing_another_result_is_a_mismatch(self):
        self.capture(bracket(), {'42': detail(('99', '11-8 7-11 12-14 9-11', '1 - 3'))})
        self.compared([{'event': '8', 'group': '42', 'reason': 'detail_result_differs'}])

    def test_a_detail_page_that_lists_the_game_as_unplayed_is_a_mismatch(self):
        self.capture(bracket(), {'42': detail(('99', '', '0 - 0'))})
        self.compared([{'event': '8', 'group': '42', 'reason': 'detail_result_differs'}])

    def test_a_detail_page_bound_to_other_games_is_a_mismatch(self):
        for games in ([('100', PLAYED, '1 - 3')], [('99', PLAYED, '1 - 3'), ('100', PLAYED, '1 - 3')], []):
            with self.subTest(games=[game for game, _, _ in games]):
                self.capture(bracket(), {'42': detail(*games)})
                self.compared([{'event': '8', 'group': '42', 'reason': 'detail_game_binding_differs'}])

    def test_a_detail_page_with_an_invalid_result_is_a_mismatch_naming_the_fault(self):
        self.capture(bracket(), {'42': detail(('99', 'W.O', '1 - 3'))})
        self.compared([{'event': '8', 'group': '42', 'reason': 'walkover_excluded_from_played_results'}])

    def test_a_result_whose_detail_page_was_never_captured_is_counted_not_judged(self):
        self.capture(bracket())
        self.compared(details_not_cached=1)

    def test_a_detail_page_of_another_discipline_is_left_to_the_detail_importer(self):
        self.capture(bracket(), {'42': detail(('99', PLAYED, '1 - 3'), discipline=1)})
        self.compared(other_disciplines_fall_back=1)

    def test_a_group_holding_a_second_game_is_ambiguous_and_not_compared(self):
        self.capture(bracket()+undecided('100', '42'), {'42': detail(('99', PLAYED, '1 - 3'))})
        self.compared(ambiguous_groups=1)

    def test_a_compact_score_the_result_validator_rejects_is_a_fall_back_not_a_mismatch(self):
        self.capture(bracket('1,2,3,-4', winner=0))  # a fourth game after three straight wins
        self.compared(invalid_compact_scores_fall_back=1)

    def test_an_explicit_bye_is_confirmed_by_an_empty_detail_page(self):
        self.capture(bye(), {'41': detail()})
        self.compared(explicit_byes_with_empty_details=1)

    def test_an_explicit_bye_whose_detail_page_lists_a_game_is_a_mismatch(self):
        self.capture(bye(), {'41': detail(('98', PLAYED, '1 - 3'))})
        self.compared([{'event': '8', 'group': '41', 'reason': 'explicit_bye_has_detail_rows'}])

    def test_a_bye_whose_detail_page_was_never_captured_is_counted_not_judged(self):
        self.capture(bye())
        self.compared(bye_details_not_cached=1)

    def test_a_bye_sharing_its_group_with_another_game_is_not_checked(self):
        self.capture(bye()+undecided('97', '41'), {'41': detail(('98', PLAYED, '1 - 3'))})
        self.compared()

    def test_byes_and_results_on_one_page_are_each_checked_against_their_own_group(self):
        self.capture(bye()+bracket(), {'41': detail(), '42': detail(('99', PLAYED, '1 - 3'))})
        report = benchmark_brackets.compare({'requests': self.requests}, self.cache)
        self.assertEqual(report, {'counts': {'captured_source_requests': 4, 'bracket_pages': 1, 'bracket_groups': 2,
                                             'explicit_byes_with_empty_details': 1, 'exact_matches': 1}, 'mismatches': []})

    def test_a_bracket_page_missing_from_the_cache_stops_the_comparison(self):
        page = self.capture(bracket(), {'42': detail(('99', PLAYED, '1 - 3'))})
        (self.cache/f'{page}.body').unlink()
        with self.assertRaisesRegex(SourceAccessError, 'Offline cache miss'):
            benchmark_brackets.compare({'requests': self.requests}, self.cache)


class CommandTests(Captured):
    def run_main(self):
        """Run the command on this capture; returns the report it printed and its exit status."""
        manifest, printed = self.root/'provenance.json', io.StringIO()
        manifest.write_text(json.dumps({'requests': self.requests}))
        arguments = ['benchmark_brackets.py', '--input', str(manifest), '--cache', str(self.cache)]
        status = 0
        with patch.object(sys, 'argv', arguments), contextlib.redirect_stdout(printed):
            try:
                benchmark_brackets.main()
            except SystemExit as stop:
                status = stop.code
        return json.loads(printed.getvalue()), status

    def test_a_clean_comparison_prints_its_report_and_leaves_the_capture_as_it_was(self):
        self.capture(bye()+bracket(), {'41': detail(), '42': detail(('99', PLAYED, '1 - 3'))})
        before = {path.name: path.read_bytes() for path in self.cache.iterdir()}
        report, status = self.run_main()
        self.assertEqual(status, 0)
        self.assertEqual((report['counts']['exact_matches'], report['counts']['explicit_byes_with_empty_details'], report['mismatches']),
                         (1, 1, []))
        self.assertEqual({path.name: path.read_bytes() for path in self.cache.iterdir()}, before)

    def test_a_mismatch_is_printed_and_fails_the_command(self):
        self.capture(bracket(), {'42': detail(('99', '11-8 7-11 12-14 9-11', '1 - 3'))})
        report, status = self.run_main()
        self.assertEqual(status, 1)
        self.assertEqual(report['mismatches'], [{'event': '8', 'group': '42', 'reason': 'detail_result_differs'}])


if __name__ == '__main__':
    unittest.main()
