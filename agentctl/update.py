"""agentctl update: pull latest from origin (online environments only)."""
from __future__ import annotations

from pathlib import Path

from agentctl import gitops
from agentctl.config import EffectiveConfig, build_effective
from agentctl.links import LinkManager


def run_update(root: Path, cfg: EffectiveConfig, env: str, dry_run: bool = False) -> int:
    if not cfg.internet:
        print(f"Environment '{env}' is configured offline (network.internet: false).")
        print("Offline machines are updated with a bundle instead:")
        print("  1. on a connected machine: agentctl export --with-wheels")
        print("  2. copy the zip over (USB / allowed channel)")
        print("  3. here: agentctl import agent-workspace-vX.Y.Z-offline.zip")
        return 0

    if not gitops.available():
        print("FAIL git not found on PATH")
        return 1
    if not gitops.is_repo(root):
        print("FAIL not a git repository")
        return 1
    if not gitops.has_commits(root):
        print("FAIL repository has no commits yet")
        return 1

    up = gitops.upstream(root)
    if not up:
        print("FAIL no upstream branch configured.")
        print("Set one with: git push -u origin <branch>")
        return 1

    print("Fetching origin (read-only) ...")
    try:
        gitops.fetch(root)
    except gitops.GitError as e:
        print(f"FAIL {e}")
        return 1

    ab = gitops.ahead_behind(root)
    ahead, behind = ab if ab else (0, 0)
    if behind == 0:
        print(f"Already up to date (ahead {ahead}).")
        return 0

    new_commits = gitops.log_oneline(root, f"HEAD..{up}")
    print(f"{behind} commit(s) incoming:")
    for c in new_commits[:20]:
        print(f"  {c}")
    if len(new_commits) > 20:
        print(f"  ... and {len(new_commits) - 20} more")

    if dry_run:
        print("[dry-run] would run: git pull --ff-only, then re-link skills and check deps")
        from agentctl.stack.sync import sync_workspace_after_update
        sync_workspace_after_update(root, env, dry_run=True)
        return 0

    old = gitops.current_commit(root)
    try:
        gitops.pull_ff_only(root)
    except gitops.GitError as e:
        print(f"FAIL {e}")
        return 1
    new = gitops.current_commit(root)
    print(f"Updated {old[:8] if old else '?'} -> {new[:8] if new else '?'}")

    # The pull may have changed configs/*.yaml (enabled skills, link targets,
    # strategy), so rebuild the effective config from disk. The cfg argument
    # was built before the pull and is stale here -- same pattern as
    # bundle.import_bundle.
    cfg = build_effective(root, env)

    # dependencies + links
    for label, module in (("pyyaml", "yaml"), ("ruamel.yaml", "ruamel.yaml")):
        try:
            __import__(module)
        except ImportError:
            print(f"WARN {label} missing; run: agentctl bootstrap")
        else:
            print(f"deps: {label} importable")

    lm = LinkManager.from_config(root, cfg)
    for line in lm.apply(lm.plan(cfg.enabled_skills)):
        print(line)

    # Converge to the shared stack sync engine (manifest/plan/apply).
    from agentctl.stack.sync import sync_workspace_after_update
    rc_stack = sync_workspace_after_update(root, env)
    if rc_stack != 0:
        return rc_stack

    print("Done. Run 'agentctl doctor' for a full check.")
    return 0
