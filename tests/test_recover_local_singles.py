"""Small synthetic fixtures for the event-local historical importer."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from recover_local_singles import bind, participants, CATEGORY, DAY, DataError, PAIRS, WALKOVERS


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
