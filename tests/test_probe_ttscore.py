"""The connectivity probe: which pages it may ask for and when it must not ask at all (no network)."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import probe_ttscore  # noqa: E402

EVENT = 'https://app.ttscore.io/customer/24/event/'


class Robots:
    """What the source's robots.txt said, in place of the parser that would fetch it."""
    allow_all, disallow_all, fetched, unreadable, barred = False, False, 1700000000.0, None, ()

    def __init__(self, url):
        self.url = url

    def read(self):
        if self.unreadable:
            raise self.unreadable

    def mtime(self):
        return self.fetched

    def can_fetch(self, agent, url):
        return url not in self.barred


class ProbeTests(unittest.TestCase):
    def probe(self, events, *arguments, robots=Robots, pages=None):
        """Run the probe on a temporary project. Every request is answered from `pages`; any other would be real."""
        asked, naps = [], []

        def urlopen(request, timeout):
            asked.append((request.full_url, request.get_header('User-agent')))
            answer = (pages or {}).get(request.full_url)
            if answer is None:  # fail closed
                raise AssertionError(f'unexpected request: {request.full_url}')
            if isinstance(answer, Exception):
                raise answer
            page = io.BytesIO(answer.encode('utf8'))
            page.status = 200
            return contextlib.closing(page)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'data').mkdir()
            (root/'data'/'verified_events.json').write_text(json.dumps(
                [{'id': f'ttscore-{index}', 'source_url': url} for index, url in enumerate(events)]))
            with patch.object(probe_ttscore, 'ROOT', root), patch.object(probe_ttscore.urllib.robotparser, 'RobotFileParser', robots), \
                    patch.object(probe_ttscore.urllib.request, 'urlopen', urlopen), patch.object(probe_ttscore.time, 'sleep', naps.append), \
                    patch.object(sys, 'argv', ['probe_ttscore.py', *arguments]), contextlib.redirect_stdout(io.StringIO()) as printed:
                probe_ttscore.main()
            report = root/'probe-report.json'
            results = json.loads(report.read_text(encoding='utf8')) if report.exists() else None
        return results, asked, naps, printed.getvalue()

    def test_nothing_is_requested_when_robots_txt_cannot_be_read_or_denies_access(self):
        class Unreachable(Robots):
            unreadable = OSError('no route to host')

        class Denied(Robots):
            disallow_all = True

        class Empty(Robots):
            fetched = None
        for robots, reason in ((Unreachable, 'robots.txt unavailable: no route to host; stopping.'),
                               (Denied, 'robots.txt denies automated access; stopping.'),
                               (Empty, 'Could not read robots.txt; skipping automated requests.')):
            results, asked, _, said = self.probe([EVENT+'777'], robots=robots)
            self.assertEqual((results, asked, said.strip()), (None, [], reason))

    def test_only_known_public_event_pages_are_asked_for_and_each_answer_is_recorded(self):
        class Barred(Robots):
            barred = (EVENT+'779',)
        events = [EVENT+'777', 'https://example.org/customer/24/event/1', EVENT+'778/admin', EVENT+'779', EVENT+'780', EVENT+'781',
                  'https://app.ttscore.io/customer/25/event/5']
        pages = {EVENT+'777': '<html><h1 class="t">Open <b>Cup</b> &amp; more</h1><table><tr></tr></table></html>',
                 EVENT+'780': urllib.error.HTTPError(EVENT+'780', 403, 'Forbidden', None, None),
                 EVENT+'781': OSError('timed out')}
        results, asked, naps, _ = self.probe(events, '--max-events', '10', '--delay', '0', robots=Barred, pages=pages)
        self.assertEqual([url for url, _ in asked], [EVENT+'777', EVENT+'780', EVENT+'781'],
                         'other hosts, other paths, other customers and pages robots.txt bars are never requested')
        self.assertEqual({agent for _, agent in asked}, {probe_ttscore.USER_AGENT})
        self.assertEqual(results, {'target': 'TTScore customer 24', 'results': [
            {'id': 'ttscore-0', 'url': EVENT+'777', 'status': 200, 'h1': 'Open  Cup  & more', 'has_html_tables': True, 'mentions_xhr': False},
            {'id': 'ttscore-3', 'status': 'robots_disallowed'},
            {'id': 'ttscore-4', 'url': EVENT+'780', 'status': 403, 'error': 'HTTP error: no bypass attempted'},
            {'id': 'ttscore-5', 'url': EVENT+'781', 'status': 'unavailable', 'error': 'timed out'}]})
        self.assertEqual(naps, [1, 1, 1], 'at least a second passes after every request, whatever delay was asked for')

    def test_a_run_never_asks_for_more_than_thirty_pages(self):
        events = [EVENT+str(number) for number in range(100, 140)]
        pages = {url: '<p>fetch(1)</p>' for url in events}
        results, asked, naps, _ = self.probe(events, '--max-events', '100', pages=pages)
        self.assertEqual((len(asked), naps), (30, [2]*30))
        self.assertEqual(results['results'][0], {'id': 'ttscore-0', 'url': EVENT+'100', 'status': 200, 'h1': None,
                                                 'has_html_tables': False, 'mentions_xhr': True})
        self.assertEqual(len(self.probe(events, pages=pages)[1]), 5, 'five pages unless more are asked for')
        self.assertEqual(self.probe(events, '--max-events', '-3', pages=pages)[1], [])


if __name__ == '__main__':
    unittest.main()
