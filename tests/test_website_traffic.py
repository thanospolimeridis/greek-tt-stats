"""Offline checks for the public website traffic chart."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

from scripts import website_traffic as traffic

START, DAY = traffic.START, traffic.DAY


class TrafficTest(unittest.TestCase):
    def test_midnight_and_empty_days(self):
        # First visit is at midnight, the next is two days later.
        hours = [(0, 0), (0, 16), (2, 0), (3, 0), (3, 1)]
        def hits(start, end):
            return sum(((start-START).days, 0) <= h <= ((end-START).days, 0) for h in hours)
        with tempfile.TemporaryDirectory() as folder, patch.object(traffic, 'count', hits):
            self.assertEqual(traffic.history(Path(folder)/'visits.csv', START+3*DAY), [2, 0, 1])

    def test_formatted_count_and_missing_day(self):
        empty = HTTPError('', 404, '', {}, BytesIO(b'{"count":"0"}'))
        with patch.object(traffic.time, 'sleep'), patch.object(traffic, 'urlopen',
                side_effect=[BytesIO('{"count":"1 234"}'.encode()), empty]) as get:
            self.assertEqual(traffic.count(START, START+DAY), 1234)
            self.assertTrue(get.call_args.args[0].endswith('counter/%2F.json?start=2026-12-05&end=2026-12-06'))
            self.assertEqual(traffic.count(START, START), 0)

    def test_unavailable_or_invalid_is_not_zero(self):
        with patch.object(traffic.time, 'sleep'), patch.object(traffic, 'urlopen',
                side_effect=[BytesIO(b'{"count":"-2"}'), HTTPError('', 403, '', {}, None)]):
            with self.assertRaises(ValueError):
                traffic.count(START, START)
            with self.assertRaises(HTTPError):
                traffic.count(START, START)

    def test_backfill_and_recheck_last_two_days(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(traffic, 'visits_before') as get:
            path = Path(folder)/'visits.csv'
            path.write_text('date,visits\n2026-12-05,1\n2026-12-06,3\n2026-12-07,0\n')
            get.side_effect = lambda day: (day - START).days
            self.assertEqual(traffic.history(path, START+5*DAY), [1]*5)
            get.return_value = 0
            get.side_effect = None
            with self.assertRaises(ValueError):
                traffic.history(path, START+5*DAY)

    def test_declining_prefix_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(traffic, 'visits_before', side_effect=[3, 4]):
            with self.assertRaises(ValueError):
                traffic.history(Path(folder)/'visits.csv', START+2*DAY)

    def test_change_needs_two_complete_windows(self):
        self.assertIn('60 days', traffic.comparison([2]*59))
        self.assertEqual(traffic.comparison([0]*30+[1]*30), 'No prior visits')
        self.assertEqual(traffic.comparison([100, 100]+[4]*30+[3]*30), '-25.0%')

    def test_svg_and_full_window_at_left_edge(self):
        for days in (1, 6, 7, 16, 90, 96):
            svg = traffic.chart([2]*days)
            root = ET.fromstring(svg)
            self.assertEqual(len(root.findall('.//{*}rect/{*}title')), min(90, days))
            self.assertEqual('7-day average' in svg, days >= 7)
            if days == 96:
                self.assertIn('192 visits', svg)
                self.assertEqual(len(root.findall('{*}polyline')[-1].get('points').split()), 90)
