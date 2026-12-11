# -*- coding: utf-8 -*-
"""PILOT-01 self-test cases.

Filename deliberately does NOT match ``test_*.py`` so the regular suite
traversal never collects it (W1 warmup measurement: directory scan collects
nothing; an explicit file argument force-collects — which is exactly how
the runner invokes it, contract §4 self-test).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pilot_target import pilot_add  # noqa: E402


class PilotAddTests(unittest.TestCase):
    def test_pilot_add_returns_sum(self):
        self.assertEqual(pilot_add(2, 3), 5)


if __name__ == "__main__":
    unittest.main()
