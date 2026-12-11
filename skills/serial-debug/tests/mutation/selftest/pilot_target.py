# -*- coding: utf-8 -*-
"""PILOT-01 self-test target (contract §4 self-test).

Tiny pure function mutated by the runner's built-in self-test mutant
(addition degraded to subtraction). Never imported by the regular suite;
only collected when ``tests/mutation/selftest/pilot_cases.py`` is passed to
pytest explicitly.
"""


def pilot_add(a, b):
    return a + b
