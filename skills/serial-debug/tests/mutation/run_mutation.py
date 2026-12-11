# -*- coding: utf-8 -*-
"""serial-debug 历史 bug 突变 runner（批次 b-20261211-histbug-mutation）。

契约：docs/batches/b-20261211-histbug-mutation/contract.md §3/§4/§6。

用法（一律用技能 venv 的 python.exe；工作目录任意，pytest 子进程 cwd=技能根）::

    .venv\\Scripts\\python.exe tests/mutation/run_mutation.py --list
    .venv\\Scripts\\python.exe tests/mutation/run_mutation.py --bug PILOT-01
    .venv\\Scripts\\python.exe tests/mutation/run_mutation.py --bug PILOT-02 --timeout 1
    .venv\\Scripts\\python.exe tests/mutation/run_mutation.py --all [--component bridge]
        [--timeout 300] [--pytest-args "-k xxx"] [--results <json路径>]

模式与落盘：
    --list           只打印 registry 清单（recipes 缺失→空集+警告），不跑测试、不落盘
    --bug ID...      只跑指定 mutant（可多次），只输出判定，不写任何文件（契约 §4）
    --all            全量：先基线（全部 target_tests 并集在 HEAD 一次跑绿）再逐 mutant；
                     落盘 docs/batches/b-20261211-histbug-mutation/mutation-results.json
                     + mutation-report.md（--results 可覆盖 json 路径）
    --component C    等价 --all 但按组件过滤（可多次）

退出码：0=安全完成（survivor/timeout 属数据，非 runner 失败）；1=不安全（恢复失败或
出现新增脏项）；2=拒绝运行（脏树守卫 / 选择为空）；3=--all 基线红（配方 target_tests
失效，blocked 判定已落盘）；130=Ctrl+C（已恢复）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

MUTATION_DIR = Path(__file__).resolve().parent
SKILL_ROOT = MUTATION_DIR.parents[1]
if str(MUTATION_DIR) not in sys.path:
    sys.path.insert(0, str(MUTATION_DIR))

import registry  # noqa: E402  (same-directory module)

BATCH_DIR = SKILL_ROOT / "docs" / "batches" / "b-20261211-histbug-mutation"
DEFAULT_RESULTS_JSON = BATCH_DIR / "mutation-results.json"
DEFAULT_REPORT_MD = BATCH_DIR / "mutation-report.md"
DEFAULT_TIMEOUT_S = 300.0
PYTEST_BASE_ARGS = ["-q", "--tb=short", "-rf"]

EXIT_OK = 0
EXIT_UNSAFE = 1
EXIT_REFUSED = 2
EXIT_BASELINE_RED = 3
EXIT_INTERRUPTED = 130


class MutationError(RuntimeError):
    """Guard/apply/restore 失败：必须中止当前 mutant 或整个跑批。"""


def eprint(*args):
    print(*args, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- git 守卫

def _git(args, check=True):
    proc = subprocess.run(["git", *args], cwd=SKILL_ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise MutationError(
            f"git {' '.join(args)} failed rc={proc.returncode}: {proc.stderr.strip()}")
    return proc


def porcelain_entries(paths=()):
    out = _git(["status", "--porcelain", "--", *paths]).stdout
    return [line for line in out.splitlines() if line.strip()]


def is_tracked(rel_posix):
    return _git(["ls-files", "--error-unmatch", rel_posix], check=False).returncode == 0


def guard_tree(mutants):
    """脏树守卫（exit 2）。

    本工作区落地口径（README「安全协议」节详述理由）：共享工作区长期存在与
    本批无关的并行轨脏项（progress/progress.md、根 .gitignore、截图、
    .agent-teams/ 等），全局 porcelain 非空即拒绝会让 runner 永远无法运行；
    故守卫收敛到契约真正要保护的不变量——产品码 scripts/ windows/ 零改动、
    所选配方的已跟踪目标文件相对 HEAD 零改动。跑批结束后另有快照差集复核
    （不得新增任何脏项），两者合起来等价于 §4 的「开跑前拒绝脏树 / 结束后
    树必须回到干净」。
    """
    product = porcelain_entries(["scripts", "windows"])
    if product:
        eprint("[guard] REFUSED (exit 2): product code under scripts/ or windows/ "
               "has uncommitted changes:")
        for line in product:
            eprint("    " + line)
        raise SystemExit(EXIT_REFUSED)
    targets = sorted({f["path"] for m in mutants for f in m["files"]})
    tracked = [p for p in targets if (SKILL_ROOT / p).is_file() and is_tracked(p)]
    dirty = porcelain_entries(tracked) if tracked else []
    if dirty:
        eprint("[guard] REFUSED (exit 2): mutation target file(s) differ from HEAD:")
        for line in dirty:
            eprint("    " + line)
        raise SystemExit(EXIT_REFUSED)


# --------------------------------------------------------------------------- apply/restore

def _match_plan(original, rel, find, replace):
    """两级匹配链（README「匹配链规则」节；同时兼容两份配方文件的行尾约定）：

    ① 原字节直接 count==1 → 字节级精确替换，不做任何归一
       （recipes_gui.py 约定：find/replace 已按 CRLF 形态字节级书写）；
    ② 未命中且文件为纯 CRLF → CRLF→LF 归一后 count==1 匹配替换，再按原行尾
       （CRLF）整文件转回写盘（recipes_service.py 约定：find/replace 按 LF 书写；
       归一往返对纯 CRLF 文件字节级无损）。
    两级都未命中 / 命中多次 → invalid recipe（MutationError）。
    返回 (final_bytes, mode)。
    """
    raw_count = original.count(find)
    if raw_count == 1:
        return original.replace(find, replace, 1), "byte-exact"
    if raw_count > 1:
        raise MutationError(f"{rel}: find appears {raw_count} time(s) in raw bytes "
                            "(must be exactly 1)")
    has_crlf = b"\r\n" in original
    lone_lf = re.search(rb"(?<!\r)\n", original) is not None
    lone_cr = re.search(rb"\r(?!\n)", original) is not None
    if lone_cr or (has_crlf and lone_lf):
        raise MutationError(f"{rel}: find not found in raw bytes and file has mixed "
                            "line endings; cannot normalize safely -> invalid recipe")
    if has_crlf:  # 纯 CRLF：归一匹配（service 配方路径）
        normalized = original.replace(b"\r\n", b"\n")
        norm_count = normalized.count(find)
        if norm_count == 1:
            replaced = normalized.replace(find, replace, 1)
            return replaced.replace(b"\n", b"\r\n"), "crlf-normalized"
        if norm_count > 1:
            raise MutationError(f"{rel}: find appears {norm_count} time(s) in "
                                "EOL-normalized text (must be exactly 1)")
    raise MutationError(f"{rel}: find not found (byte-exact nor EOL-normalized); "
                        "invalid recipe")


def apply_mutant(mutant):
    """施加突变（两级匹配链，见 _match_plan）。

    同一文件的多个条目按配方顺序**累积**施加：每个文件只读一次（留存原始
    字节），后续条目在前一条目的结果字节上匹配替换；全部条目校验通过后，
    每个文件恰好写盘一次（多文件/多条目配方不存在半途失败，也不会发生
    「后一条目基于陈旧状态覆盖前一条目效果」）。restore 用每文件留存的原始
    字节写回并 sha256 复核（与条目顺序无关）。
    """
    originals = {}   # rel -> 原始字节（本 mutant 动笔前的状态）
    currents = {}    # rel -> 已累积条目效果后的字节
    paths = {}       # rel -> Path
    modes = {}       # rel -> 匹配模式说明
    for entry in mutant["files"]:
        rel = entry["path"]
        path = SKILL_ROOT / rel
        try:
            path.resolve().relative_to(SKILL_ROOT)
        except ValueError:
            raise MutationError(f"{rel}: path escapes skill root; refusing") from None
        if not path.is_file():
            raise MutationError(f"{rel}: target file missing")
        if rel not in originals:
            data = path.read_bytes()
            originals[rel] = data
            currents[rel] = data
            paths[rel] = path
        find = entry["find"].encode("utf-8")
        replace = entry["replace"].encode("utf-8")
        final, mode = _match_plan(currents[rel], rel, find, replace)
        if final == currents[rel]:
            raise MutationError(f"{rel}: replacement yields identical bytes "
                                "(no-op recipe entry)")
        currents[rel] = final
        modes.setdefault(rel, []).append(mode)
    plans = []
    for rel, path in paths.items():  # 全部校验通过后才动笔，每文件恰好写一次
        path.write_bytes(currents[rel])
        plans.append({"path": path, "rel": rel, "original": originals[rel],
                      "final": currents[rel],
                      "sha256": hashlib.sha256(originals[rel]).hexdigest(),
                      "mode": "+".join(modes[rel])})
    return plans


def restore_plans(plans):
    """写回原字节并 sha256 复核；失败重试一次，仍失败视为不安全状态抛错。"""
    for plan in plans:
        plan["path"].write_bytes(plan["original"])
        digest = hashlib.sha256(plan["path"].read_bytes()).hexdigest()
        if digest != plan["sha256"]:
            plan["path"].write_bytes(plan["original"])
            digest = hashlib.sha256(plan["path"].read_bytes()).hexdigest()
        if digest != plan["sha256"]:
            raise MutationError(f"{plan['rel']}: sha256 mismatch after restore; tree UNSAFE")


# --------------------------------------------------------------------------- pytest 子进程

def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value


def parse_failed(stdout):
    failed = []
    for line in stdout.splitlines():
        if line.startswith("FAILED"):
            # pytest 按平台分隔符打印节点 id；归一为 posix 以便与配方
            # target_tests/known_cover（正斜杠）直接比对。
            node = line[len("FAILED"):].split(" - ")[0].strip().replace("\\", "/")
            if node and node not in failed:
                failed.append(node)
    return failed


def _drop_pycache(mutant):
    """删除被突变文件同目录的 __pycache__。

    防护同尺寸+同秒改写下的陈旧字节码：CPython 以 (mtime 秒, size) 校验 pyc，
    True→False 这类等长替换在同秒内完成时旧 pyc 会被判定有效，pytest 子进程
    可能读到突变态/修复态之外的字节码。目录均被 gitignore，不产生脏项。
    """
    for f in mutant["files"]:
        cache = (SKILL_ROOT / f["path"]).parent / "__pycache__"
        if cache.is_dir():
            shutil.rmtree(cache, ignore_errors=True)


def run_pytest(targets, timeout_s, extra_args):
    """独立 python 进程跑 pytest（sys.modules 缓存会吃掉突变，故每 mutant 新进程）。"""
    cmd = [sys.executable, "-m", "pytest", *targets, *PYTEST_BASE_ARGS, *extra_args]
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"  # 被杀的子进程不得留下突变态 .pyc
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(cmd, cwd=SKILL_ROOT, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout_s)
        rc, out, err = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:  # run() 已杀掉子进程
        rc, out, err, timed_out = None, _as_text(exc.stdout), _as_text(exc.stderr), True
    return {"cmd": cmd, "exit": rc, "timed_out": timed_out,
            "duration_s": round(time.monotonic() - started, 3),
            "stdout": out, "stderr": err, "failed": parse_failed(out)}


def run_verdict(result):
    """把一次 pytest 运行映射为 green/red/timeout/blocked（killed 由调用方合成）。"""
    if result["timed_out"]:
        return "timeout", "pytest exceeded --timeout and was killed " \
                          "(not a kill; recipe must be reshaped to fail fast)"
    rc = result["exit"]
    if rc == 0 and not result["failed"]:
        return "green", ""
    if rc == 1 or result["failed"]:
        return "red", "pytest reported failing tests"
    if rc == 5:
        return "blocked", "pytest collected no tests (check target_tests paths)"
    return "blocked", f"pytest exited rc={rc} (interrupted/internal error)"


# --------------------------------------------------------------------------- 单 mutant 执行

def run_mutant(mutant, timeout_s, extra_args, shared_baseline=None):
    """单 mutant 全链路：基线(HEAD)绿→apply→pytest→restore→verdict。

    shared_baseline 传 --all 的共享基线结果（dict，含 green/duration_s/failed）；
    None 则为本 mutant 单独跑基线（--bug 模式）。
    """
    targets = list(dict.fromkeys(mutant["target_tests"]))
    entry = {
        "id": mutant["id"], "component": mutant["component"], "title": mutant["title"],
        "fix_commit": mutant["fix_commit"], "target_tests": targets,
        "known_cover": mutant.get("known_cover", "") or "",
        "applied_files": sorted({f["path"] for f in mutant["files"]}),
    }
    if shared_baseline is None:
        _drop_pycache(mutant)
        baseline = run_pytest(targets, timeout_s, extra_args)
        b_verdict, _ = run_verdict(baseline)
        baseline_green = b_verdict == "green"
        entry["baseline"] = {"green": baseline_green, "duration_s": baseline["duration_s"],
                             "failed": baseline["failed"], "shared": False}
    else:
        baseline_green = bool(shared_baseline["green"])
        entry["baseline"] = {"green": baseline_green,
                             "duration_s": shared_baseline["duration_s"],
                             "failed": shared_baseline["failed"], "shared": True}
    if not baseline_green:
        entry["verdict"] = "blocked"
        entry["reason"] = "baseline (HEAD) not green for target_tests; recipe invalid"
        return entry
    try:
        plans = apply_mutant(mutant)
    except MutationError as exc:
        entry["verdict"] = "blocked"
        entry["reason"] = f"apply failed: {exc}"
        return entry
    entry["restore"] = {"sha256_verified": False}
    try:
        try:
            _drop_pycache(mutant)
            result = run_pytest(targets, timeout_s, extra_args)
            entry["duration_s"] = result["duration_s"]
            entry["failed_tests"] = result["failed"]
            verdict, why = run_verdict(result)
            if verdict == "red":
                entry["verdict"] = "killed"
                entry["reason"] = "mutant state red (>=1 target test failed)"
            elif verdict == "green":
                entry["verdict"] = "survivor"
                entry["reason"] = "mutant state still green (gap: no test kills this mutant)"
            else:
                entry["verdict"] = verdict
                entry["reason"] = why
        finally:
            restore_plans(plans)
            entry["restore"]["sha256_verified"] = True
    except MutationError as exc:
        entry["verdict"] = "blocked"
        entry["reason"] = str(exc)
        entry["unsafe"] = True
    entry["known_cover_hit"] = bool(entry["known_cover"]) and \
        entry["known_cover"] in entry.get("failed_tests", [])
    return entry


# --------------------------------------------------------------------------- 输出

def print_listing(mutants, warnings):
    counts = {}
    for m in mutants:
        counts[m["component"]] = counts.get(m["component"], 0) + 1
    parts = " ".join(f"[{k}: {v}]" for k, v in sorted(counts.items()))
    print(f"mutation registry: {len(mutants)} mutant(s) {parts}".rstrip())
    for w in warnings:
        print(f"warning: {w}")
    print()
    for m in mutants:
        cover = m.get("known_cover") or "<gap: no known_cover>"
        print(f"{m['id']}  ({m['component']})  {m['title']}")
        print(f"    fix_commit: {m['fix_commit']}")
        print(f"    targets: {'; '.join(m['target_tests'])}")
        print(f"    cover:   {cover}")
    if not mutants:
        print("(empty registry: recipes modules missing or invalid; --list still works)")


def summarize(results):
    hb = [e for e in results["mutants"] if e["component"] != "selftest"]
    st = [e for e in results["mutants"] if e["component"] == "selftest"]

    def tally(entries):
        t = {"total": len(entries), "killed": 0, "survivor": 0, "timeout": 0, "blocked": 0}
        for e in entries:
            t[e["verdict"]] = t.get(e["verdict"], 0) + 1
        return t

    summary = {"hb": tally(hb), "selftest": tally(st)}
    summary["hb_kill_rate"] = (f"{summary['hb']['killed']}/{summary['hb']['total']}"
                               if summary["hb"]["total"]
                               else "n/a (no HB recipes loaded)")
    return summary


def write_results(results, results_path):
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")


def write_report(results, report_path, command_line):
    s = results["summary"]
    b = results.get("baseline", {})
    tree = results.get("final_tree", {})
    env = results.get("environment", {})
    lines = [
        "# 突变基线跑批报告（b-20261211-histbug-mutation）",
        "",
        f"- 生成时间：{results['generated_at']}",
        f"- 命令：`{command_line}`",
        f"- 环境：Python {env.get('python_version', '?')}，{env.get('pytest_version', '?')}；"
        f"解释器 {results['runner']['python']}；pytest 子进程 cwd={results['runner']['cwd']}，"
        f"QT_QPA_PLATFORM=offscreen，--timeout {results['runner']['timeout_s']}s",
        f"- 起止：{env.get('started_at', '?')} → {env.get('finished_at', '?')}（UTC），"
        f"总耗时 {env.get('total_duration_s', '?')}s",
        f"- 基线：{'绿（全部 target_tests 并集在 HEAD 一次跑通）' if b.get('green') else '红/未跑'}"
        f"，{b.get('targets', 0)} 个节点，{b.get('duration_s', '-')}s",
        f"- 树清洁复核：{'通过' if tree.get('clean') else '失败'}（{tree.get('note', '')}）",
        "",
        "## 汇总",
        "",
        f"- HB 配方：{s['hb']['total']} 条 — killed {s['hb']['killed']}，"
        f"survivor {s['hb']['survivor']}，timeout {s['hb']['timeout']}，"
        f"blocked {s['hb']['blocked']}；killed 率 {s['hb_kill_rate']}",
        f"- 自检（selftest）：{s['selftest']['total']} 条 — killed {s['selftest']['killed']}，"
        f"timeout {s['selftest']['timeout']}，survivor {s['selftest']['survivor']}，"
        f"blocked {s['selftest']['blocked']}",
        "",
        "## 判定明细",
        "",
        "| ID | 组件 | 判定 | 命中测试（首个命中在前） | 耗时s | 恢复 | 说明 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for e in results["mutants"]:
        killed_by = "; ".join(e.get("failed_tests", [])[:3])
        if len(e.get("failed_tests", [])) > 3:
            killed_by += f" (+{len(e['failed_tests']) - 3} more)"
        restore = "sha256 OK" if e.get("restore", {}).get("sha256_verified") else "n/a"
        lines.append(f"| {e['id']} | {e['component']} | {e['verdict']} | "
                     f"{killed_by or '-'} | {e.get('duration_s', '-')} | {restore} | "
                     f"{e.get('reason', '')} |")
    survivors = [e for e in results["mutants"] if e["verdict"] == "survivor"]
    lines += ["", "## Survivor 清单与初判", ""]
    if not survivors:
        lines.append("无 survivor——本次跑批全部真实配方均被测试套件杀死（≥1 项 target 红）。")
    else:
        lines += ["| ID | 组件 | 初判 | 依据 |", "| --- | --- | --- | --- |"]
        for e in survivors:
            if not e.get("known_cover"):
                judge = "测试缺口"
                basis = ("registry 中无 known_cover（tests/ 无既有杀手），target 冒烟保持现状，"
                         "待 gap-tester 补杀伤回归并回填 target_tests（契约 §4）")
            else:
                judge = "疑似配方缺陷 / known_cover 失效"
                basis = (f"known_cover={e['known_cover']} 存在却在突变态未红——"
                         "需核对 find/replace 是否忠实复刻缺陷态（细节交 T5 修正）")
            lines.append(f"| {e['id']} | {e['component']} | {judge} | {basis} |")
    lines += [
        "",
        "## 处置注记",
        "",
        "- survivor 初判与清单见上节；处置统一为交 gap-tester（T5）补杀伤回归并回填 "
        "target_tests（契约 §4）。",
        "- timeout / blocked：不算 killed；配方须改造成快速失败后复跑（契约 §4）。",
        "- killed 且 known_cover 未出现在 killed_by：说明杀伤来自其他测试，"
        "known_cover 指向需修订（数据记录在 mutation-results.json 的 known_cover_hit）。",
        "",
        f"机器可读结果：`{results.get('results_path', DEFAULT_RESULTS_JSON.name)}`",
        "",
    ]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- CLI

def build_parser():
    p = argparse.ArgumentParser(
        description="serial-debug historical-bug mutation runner "
                    "(contract b-20261211-histbug-mutation §3/§4/§6)")
    p.add_argument("--list", action="store_true",
                   help="print the aggregated registry and exit (defensive: missing "
                        "recipes modules degrade to empty set + warning)")
    p.add_argument("--bug", action="append", default=[], metavar="ID",
                   help="run one mutant by id (repeatable); prints verdicts only, "
                        "writes nothing")
    p.add_argument("--all", action="store_true",
                   help="baseline + batch over all (filtered) mutants; writes "
                        "mutation-results.json + mutation-report.md")
    p.add_argument("--component", action="append", default=[], metavar="C",
                   help="component filter (repeatable); implies batch mode")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S,
                   help="per pytest-run timeout in seconds (default 300)")
    p.add_argument("--pytest-args", default="",
                   help="extra args string passed through to pytest (quote as one shell string)")
    p.add_argument("--results", default=None,
                   help="override the mutation-results.json path (batch mode only)")
    return p


def select_mutants(args, mutants):
    """返回 (selected, batch_mode)；选择为空或 id 未知一律 exit 2。"""
    if args.bug:
        by_id = {m["id"]: m for m in mutants}
        unknown = [b for b in args.bug if b not in by_id]
        if unknown:
            eprint(f"[select] unknown mutant id(s): {', '.join(unknown)} (see --list)")
            raise SystemExit(EXIT_REFUSED)
        return [by_id[b] for b in args.bug], False
    pool = mutants
    if args.component:
        wanted = set(args.component)
        pool = [m for m in pool if m["component"] in wanted]
    if args.all or args.component:
        if not pool:
            eprint("[select] no mutants matched the selection (see --list)")
            raise SystemExit(EXIT_REFUSED)
        return pool, True
    eprint("[select] nothing to do; pass --list, --bug ID (repeatable), --all or --component C")
    raise SystemExit(EXIT_REFUSED)


def split_pytest_args(raw):
    raw = raw.strip()
    if not raw:
        return []
    return shlex.split(raw)


def final_tree_check(pre_snapshot):
    post = set(porcelain_entries())
    new = sorted(post - pre_snapshot)
    if new:
        eprint("[tree] UNSAFE: new git entries appeared during the run:")
        for line in new:
            eprint("    " + line)
        return False
    return True


def _install_crash_signal():
    """Windows Ctrl+Break（SIGBREAK）与 Ctrl+C（SIGINT→KeyboardInterrupt）都走恢复路径。"""
    if sys.platform == "win32":
        def _raise_interrupt(signum, frame):
            raise KeyboardInterrupt
        try:
            signal.signal(signal.SIGBREAK, _raise_interrupt)
        except (OSError, ValueError):
            pass


def probe_pytest_version():
    """pytest --version 首行（报告「环境」注明用）。"""
    try:
        proc = subprocess.run([sys.executable, "-m", "pytest", "--version"], cwd=SKILL_ROOT,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
        first = (proc.stdout or "").splitlines()
        return first[0].strip() if first else "unknown"
    except Exception:
        return "unknown"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    _install_crash_signal()
    args = build_parser().parse_args(argv)
    if ".venv" not in Path(sys.executable).parts:
        eprint(f"[warn] not running under the skill venv ({sys.executable}); "
               "GUI target_tests may fail to import PySide6")

    mutants, warnings = registry.collect_mutants()
    for w in warnings:
        eprint("[registry] " + w)

    if args.list:
        print_listing(mutants, warnings)
        return EXIT_OK

    selected, batch = select_mutants(args, mutants)
    extra = split_pytest_args(args.pytest_args)
    guard_tree(selected)
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    run_started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    wall_start = time.monotonic()
    pre_snapshot = set(porcelain_entries())

    command_line = "run_mutation.py " + " ".join(argv if argv is not None else sys.argv[1:])
    results = {
        "schema": "b-20261211-histbug-mutation/mutation-results v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}."
                              f"{sys.version_info.micro}",
            "pytest_version": probe_pytest_version(),
            "started_at": run_started_at,
        },
        "runner": {"python": sys.executable, "cwd": str(SKILL_ROOT),
                   "timeout_s": args.timeout, "pytest_base_args": PYTEST_BASE_ARGS,
                   "pytest_extra_args": extra, "env": {"QT_QPA_PLATFORM": "offscreen"}},
        "selection": {"mode": "all" if batch else "bug", "bug_ids": list(args.bug),
                      "components": list(args.component),
                      "mutants": [m["id"] for m in selected]},
        "guard": {"product_code_pristine": True, "targets_pristine": True,
                  "pre_run_porcelain_entries": len(pre_snapshot)},
        "mutants": [],
    }
    exit_code = EXIT_OK
    unsafe = False
    try:
        if batch:
            union = []
            for m in selected:
                for t in m["target_tests"]:
                    if t not in union:
                        union.append(t)
            baseline = run_pytest(union, args.timeout, extra)
            b_verdict, b_why = run_verdict(baseline)
            results["baseline"] = {"green": b_verdict == "green", "targets": len(union),
                                   "duration_s": baseline["duration_s"],
                                   "failed": baseline["failed"], "reason": b_why}
            eprint(f"[baseline] {len(union)} target node(s) in HEAD: "
                   f"{'GREEN' if b_verdict == 'green' else b_verdict.upper()} "
                   f"({baseline['duration_s']}s)")
            if b_verdict != "green":
                for m in selected:
                    results["mutants"].append({
                        "id": m["id"], "component": m["component"], "title": m["title"],
                        "verdict": "blocked",
                        "reason": "batch baseline (HEAD) not green; fix target_tests first",
                        "applied_files": sorted({f["path"] for f in m["files"]})})
                results["summary"] = summarize(results)
                exit_code = EXIT_BASELINE_RED
            else:
                for m in selected:
                    entry = run_mutant(m, args.timeout, extra,
                                       shared_baseline=results["baseline"])
                    results["mutants"].append(entry)
                    eprint(f"[{entry['id']}] {entry['verdict'].upper()} — {entry.get('reason', '')}"
                           + (f" killed_by={entry['failed_tests']}"
                              if entry["verdict"] == "killed" else ""))
                    if entry.get("unsafe"):
                        eprint(f"[{entry['id']}] UNSAFE restore; aborting batch")
                        unsafe = True
                        break
        else:
            for m in selected:
                entry = run_mutant(m, args.timeout, extra)
                results["mutants"].append(entry)
                eprint(f"[{entry['id']}] {entry['verdict'].upper()} — {entry.get('reason', '')}"
                       + (f" killed_by={entry['failed_tests']}"
                          if entry["verdict"] == "killed" else ""))
                if entry.get("unsafe"):
                    unsafe = True
                    break
    except KeyboardInterrupt:
        eprint("[runner] Ctrl+C: in-flight mutation was restored by its finally block")
        clean = final_tree_check(pre_snapshot)
        eprint("[runner] tree clean: " + ("yes" if clean else "NO — inspect immediately"))
        return EXIT_INTERRUPTED

    if unsafe:
        exit_code = EXIT_UNSAFE
    clean = final_tree_check(pre_snapshot)
    results["environment"]["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results["environment"]["total_duration_s"] = round(time.monotonic() - wall_start, 3)
    results["final_tree"] = {
        "clean": clean,
        "note": "no new git entries vs pre-run snapshot; applied files sha256-verified"
                if clean else "NEW DIRTY ENTRIES APPEARED — inspect immediately"}

    if batch:
        results["summary"] = summarize(results)
        results_path = Path(args.results) if args.results else DEFAULT_RESULTS_JSON
        results["results_path"] = str(results_path)
        write_results(results, results_path)
        eprint(f"[results] wrote {results_path}")
        if exit_code == EXIT_OK:
            write_report(results, DEFAULT_REPORT_MD, command_line)
            eprint(f"[results] wrote {DEFAULT_REPORT_MD}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
