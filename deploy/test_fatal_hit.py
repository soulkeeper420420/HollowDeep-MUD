"""Offline checks for the native correction and the class matrix."""
import unittest

import fatal_hit
from oceancrest_balance_report import CLASSES, FOES, validate

BINARY = "a" * 64
WORLD = "b" * 64


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(profession=c, foe=f, binary=BINARY, manifest=WORLD, outcome="death",
                          start_hp=18, seconds=33.2) for c in CLASSES for f in FOES]
        self.rows[0].update(outcome="win", end_hp=2, xp=9)

    def test_complete(self):
        self.assertEqual(len(validate(self.rows, BINARY, WORLD)), 24)

    def test_bad_results(self):
        for diff in [dict(end_hp=0), dict(end_hp=-1), dict(end_hp=19), dict(xp=30),
                     dict(binary=WORLD), dict(manifest=BINARY), dict(seconds=float("nan")),
                     dict(outcome="timeout"), dict(profession="unknown"), dict(outcome="death")]:
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                validate([self.rows[0] | diff, *self.rows[1:]], BINARY, WORLD)

    def test_inventory(self):
        for rows in [self.rows[:-1], self.rows + self.rows[:1], self.rows[1:] + self.rows[-1:]]:
            with self.assertRaises(ValueError):
                validate(rows, BINARY, WORLD)

    def test_unreviewed_source_rejected(self):
        for text in ["", fatal_hit.START * 2 + fatal_hit.DEAD + fatal_hit.FLEE,
                     fatal_hit.START + fatal_hit.DEAD + fatal_hit.FLEE]:
            with self.assertRaises(ValueError):
                fatal_hit.transform(text)


if __name__ == "__main__":
    unittest.main()
