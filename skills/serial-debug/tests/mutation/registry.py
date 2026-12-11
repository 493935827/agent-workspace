# -*- coding: utf-8 -*-
"""突变配方聚合层（契约 §3）：recipes_gui + recipes_service + 内置 PILOT 自检突变体。

- 防御性加载：recipes_*.py 缺失 / import 失败 / 无 MUTANTS 时一律降级为
  「空列表 + 警告」——``run_mutation.py --list`` 在零配方时仍可用（契约 §4）。
- 本模块与被加载配方必须 import 无副作用（不读写文件、不起进程、不连端口，
  且不得 import pytest / PySide6；契约 §3）。
- PILOT 突变体只作用于 tests/mutation/selftest/ 脚手架，绝不触碰产品码。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

MUTATION_DIR = Path(__file__).resolve().parent
RECIPE_MODULES = ("recipes_gui", "recipes_service")

REQUIRED_KEYS = ("id", "title", "component", "fix_commit", "symptom", "root_cause",
                 "files", "target_tests")

PILOT_MUTANTS = [
    dict(
        id="PILOT-01",
        title="自检：pilot_add 由加法退化为减法",
        component="selftest",
        fix_commit="n/a",
        symptom="pilot_add(2, 3) 返回 1 而非 5。",
        root_cause="runner 内置自检突变体：return a + b → return a - b，"
                   "验证 apply→HEAD 绿→突变红→restore 全链路。",
        files=[dict(
            path="tests/mutation/selftest/pilot_target.py",
            find="return a + b",
            replace="return a - b",
        )],
        target_tests=["tests/mutation/selftest/pilot_cases.py"],
        known_cover="tests/mutation/selftest/pilot_cases.py::"
                    "PilotAddTests::test_pilot_add_returns_sum",
        notes="契约 §4 self-test 突变体；只作用于 tests/mutation/selftest/ 脚手架，"
              "不触碰产品码。配套用例文件名不匹配 test_*.py，由 pytest 显式文件参数收集。",
    ),
    dict(
        id="PILOT-02",
        title="自检：慢突变体（验证 --timeout 判定与异常路径恢复）",
        component="selftest",
        fix_commit="n/a",
        symptom="突变态用例先睡 10s 再断言 False：默认超时下约 10s 后红（killed），"
                "--timeout 1 下 pytest 子进程被杀（timeout，不算 killed）。",
        root_cause="runner 内置自检突变体：SLOW_DELAY_SECONDS 0.0→10.0 且 "
                   "pilot_check True→False（同文件两条替换，兼验多文件条目原子性）。",
        files=[
            dict(
                path="tests/mutation/selftest/pilot_slow_target.py",
                find="SLOW_DELAY_SECONDS = 0.0",
                replace="SLOW_DELAY_SECONDS = 10.0",
            ),
            dict(
                path="tests/mutation/selftest/pilot_slow_target.py",
                find="    return True",
                replace="    return False",
            ),
        ],
        target_tests=["tests/mutation/selftest/pilot_slow_cases.py"],
        known_cover="tests/mutation/selftest/pilot_slow_cases.py::"
                    "PilotSlowTests::test_pilot_check_is_true_after_delay",
        notes="验证：--timeout 1 → timeout 判定（不算 killed）且树恢复干净；"
              "默认超时 → killed（慢路径在 300s 内仍可杀）。",
    ),
]


def load_recipes():
    """加载 recipes_* 模块；任何失败都降级为空集 + 警告（契约 §4 --list 可用性）。

    返回 (mutants, warnings)。
    """
    mutants = []
    warnings = []
    for name in RECIPE_MODULES:
        path = MUTATION_DIR / (name + ".py")
        if not path.is_file():
            warnings.append(f"{name}.py not found (not delivered yet) -> empty mutant set")
            continue
        spec = importlib.util.spec_from_file_location("serial_debug_mutation_" + name, path)
        if spec is None or spec.loader is None:
            warnings.append(f"cannot build import spec for {name}.py -> skipped")
            continue
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as exc:  # 防御性聚合：坏模块不拖垮 --list / --bug
            warnings.append(f"{name}.py failed to import ({exc!r}) -> skipped")
            continue
        items = getattr(module, "MUTANTS", None)
        if not isinstance(items, list):
            warnings.append(f"{name}.py exposes no MUTANTS list -> skipped")
            continue
        mutants.extend(items)
    return mutants, warnings


def collect_mutants():
    """聚合 recipes_* 与 PILOT，并做最小结构校验。

    非法条目丢弃并记入 warnings（stderr 可见），不让单条坏配方拖垮整批。
    返回 (valid_mutants, warnings)。
    """
    raw, warnings = load_recipes()
    raw.extend(PILOT_MUTANTS)
    valid = []
    seen_ids = set()
    for m in raw:
        mid = m.get("id") if isinstance(m, dict) else None
        label = mid if isinstance(mid, str) and mid else "<unnamed>"
        problems = []
        if not (isinstance(mid, str) and mid):
            problems.append("missing/invalid id")
        elif mid in seen_ids:
            problems.append("duplicate id")
        missing = [k for k in REQUIRED_KEYS if not m.get(k)]
        if missing:
            problems.append("missing/empty keys: " + ",".join(missing))
        files = m.get("files")
        if isinstance(files, list) and files:
            for f in files:
                if not all(isinstance(f, dict) and f.get(k) for k in ("path", "find", "replace")):
                    problems.append("file entry missing path/find/replace")
                    break
        targets = m.get("target_tests")
        if not (isinstance(targets, list) and targets):
            problems.append("target_tests must be a non-empty list")
        if problems:
            warnings.append(f"mutant {label}: invalid, dropped ({'; '.join(problems)})")
            continue
        seen_ids.add(mid)
        valid.append(m)
    return valid, warnings
