# -*- coding: utf-8 -*-
"""PILOT-02 self-test cases (slow path; naming rule documented in pilot_cases.py)."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pilot_slow_target import SLOW_DELAY_SECONDS, pilot_check  # noqa: E402


class PilotSlowTests(unittest.TestCase):
    def test_pilot_check_is_true_after_delay(self):
        time.sleep(SLOW_DELAY_SECONDS)
        self.assertIs(pilot_check(), True)


if __name__ == "__main__":
    unittest.main()
