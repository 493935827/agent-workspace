# -*- coding: utf-8 -*-
"""PILOT-02 self-test target: slow-path scaffolding for the --timeout demo.

HEAD state: zero delay and ``pilot_check()`` True (fast green).
Mutant state (PILOT-02): 10 s delay and ``pilot_check()`` False, so the
pytest child is either killed by ``--timeout`` (verdict ``timeout``) or
turns red late (verdict ``killed``) once the sleep elapses under the
default 300 s timeout. Never imported by the regular suite.
"""

SLOW_DELAY_SECONDS = 0.0


def pilot_check():
    return True
