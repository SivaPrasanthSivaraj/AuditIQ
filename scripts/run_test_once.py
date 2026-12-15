"""Run the sealed TEST evaluation exactly once, after the labels are sealed and the code is frozen.

    python -m scripts.run_test_once --checks-only          # all pre-flight checks, writes nothing
    python -m scripts.run_test_once                        # the real run (once)
    python -m scripts.run_test_once --override-reason "why a second run is justified"

Order of work:
  1. git: on ``main``, working tree clean, HEAD equals ``origin/main``;
  2. seal: ``scripts/score.py --verify-only`` checks the SHA-256 in ``data/eval_v2/SEAL.md``
     against ``data/eval_v2/test/labels.csv`` and that every TEST claim is labelled
     (score.py is the only code that opens the labels);
  3. LLM cache: every TEST bill must already be cached (``scripts.check_llm_cache``), otherwise the
     ``llm`` system would silently become NEEDS_MORE_INFO / R07 and the run is refused;
  4. database reachable, trusted TEST context loaded;
  5. one-shot guard: a prior run in ``reports/test_run_log.jsonl`` or an existing
     ``predictions/test_predictions.csv`` stops the run unless ``--override-reason`` is given
     (the reason is written to the log);
  6. predict each system from public inputs, score each, copy the pre-registered primary system to
     ``predictions/test_predictions.csv``, log the result.

Nothing here changes code, prompts or labels. Commit the new files afterwards, then fill the
``TODO-FILL`` placeholders (``python -m scripts.fill_test_results``).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SYSTEMS = ("majority", "regex", "llm")
PRIMARY_SYSTEM = "llm"  # pre-registered before the run; see docs/evaluation.md
LABELS = Path("data/eval_v2/test/labels.csv")
SEAL = Path("data/eval_v2/SEAL.md")
LOG = Path("reports/test_run_log.jsonl")
OFFICIAL = Path("predictions/test_predictions.csv")


class Refused(Exception):
    """A pre-flight check failed; nothing was run."""


def run(*command: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def check_git(cwd: Path = Path("."), *, check_remote: bool = True) -> str:
    """Return HEAD sha; raise ``Refused`` unless on a clean ``main`` equal to ``origin/main``."""

    branch = run("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=cwd).stdout.strip()
    if branch != "main":
        raise Refused(f"must run on main, currently on {branch!r}")
    dirty = run("git", "status", "--porcelain", cwd=cwd).stdout.strip()
    if dirty:
        raise Refused("working tree is not clean:\n" + dirty)
    head = run("git", "rev-parse", "HEAD", cwd=cwd).stdout.strip()
    if check_remote:
        fetched = run("git", "fetch", "origin", "main", cwd=cwd)
        if fetched.returncode != 0:
            raise Refused(f"git fetch origin main failed: {fetched.stderr.strip()}")
        remote = run("git", "rev-parse", "origin/main", cwd=cwd).stdout.strip()
        if head != remote:
            raise Refused(f"local main ({head[:8]}) differs from origin/main ({remote[:8]}); pull or push first")
    return head


def read_log(log: Path = LOG) -> list[dict]:
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_log(entry: dict, log: Path = LOG) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}
    with log.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def check_one_shot(override_reason: str | None, log: Path = LOG, official: Path = OFFICIAL) -> None:
    previous = [e for e in read_log(log) if e.get("event") == "started"]
    if (previous or official.exists()) and not override_reason:
        raise Refused(
            f"a TEST run already exists ({len(previous)} logged, {official} {'present' if official.exists() else 'absent'}); "
            "re-running needs --override-reason '<why>', which is written to the log"
        )
    if override_reason is not None and len(override_reason.strip()) < 10:
        raise Refused("--override-reason must explain the reason (at least 10 characters)")


def python(*args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, ["src", os.environ.get("PYTHONPATH", "")]))}
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, env=env)


def preflight(systems: tuple[str, ...], override_reason: str | None, *, check_remote: bool = True) -> dict:
    head = check_git(check_remote=check_remote)
    seal = python("-m", "scripts.score", "--verify-only", "--labels", str(LABELS), "--seal", str(SEAL))
    if seal.returncode != 0:
        raise Refused("seal check failed: " + (seal.stderr.strip() or seal.stdout.strip()))
    seal_info = json.loads(seal.stdout.strip().splitlines()[-1])
    if "llm" in systems:
        cache = python("-m", "scripts.check_llm_cache", "--split", "test")
        if cache.returncode != 0:
            raise Refused(
                f"LLM cache incomplete for TEST: {cache.stdout.strip()}\n"
                "fill it with a key before the freeze: python -m scripts.warm_llm_cache --split test (LLM_PROVIDER=gemini, LLM_API_KEY, LLM_MODEL), then commit data/llm_cache/"
            )
    context = python("-m", "scripts.load_eval_context", "--splits", "test")
    if context.returncode != 0:
        raise Refused("database or trusted TEST context not available: " + context.stderr.strip()[-400:])
    check_one_shot(override_reason)
    return {"git_sha": head, "seal": seal_info}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--systems", nargs="+", choices=SYSTEMS, default=list(SYSTEMS))
    parser.add_argument("--primary", choices=SYSTEMS, default=PRIMARY_SYSTEM, help="system written to predictions/test_predictions.csv")
    parser.add_argument("--checks-only", action="store_true", help="run every pre-flight check and stop; writes nothing")
    parser.add_argument("--override-reason", help="required to run a second time; logged")
    parser.add_argument("--skip-remote-check", action="store_true", help="do not compare HEAD with origin/main (offline use)")
    args = parser.parse_args()
    systems = tuple(args.systems)
    if args.primary not in systems:
        raise SystemExit(f"--primary {args.primary} must be one of --systems")
    os.environ["LLM_PROVIDER"] = "none"  # the run must be reproducible from the committed cache

    try:
        info = preflight(systems, args.override_reason, check_remote=not args.skip_remote_check)
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        sys.exit(2)
    print(f"pre-flight ok: git {info['git_sha'][:8]}, seal {info['seal']['hash_form']} hash matches, {info['seal']['labels']} labels")
    if args.checks_only:
        return

    append_log({"event": "started", "git_sha": info["git_sha"], "systems": list(systems), "primary": args.primary, "labels_sha256": info["seal"]["sha256"],
                "override_reason": args.override_reason})
    results = {}
    for system in systems:
        pred = Path(f"predictions/test_{system}.csv")
        step = python("-m", "scripts.predict", "--split", "test", "--system", system, "--out", str(pred))
        if step.returncode != 0:
            append_log({"event": "failed", "step": f"predict:{system}", "stderr": step.stderr.strip()[-400:]})
            print(f"predict {system} failed:\n{step.stderr}", file=sys.stderr)
            sys.exit(1)
        if step.stderr.strip():
            print(f"[{system}] warnings on stderr (extraction failures are scored as NEEDS_MORE_INFO/R07):\n{step.stderr.strip()[-800:]}", file=sys.stderr)
        scored = python("-m", "scripts.score", "--pred", str(pred), "--labels", str(LABELS), "--seal", str(SEAL), "--out", f"reports/test_{system}")
        if scored.returncode != 0:
            append_log({"event": "failed", "step": f"score:{system}", "stderr": scored.stderr.strip()[-400:]})
            print(f"score {system} failed:\n{scored.stderr}", file=sys.stderr)
            sys.exit(1)
        results[system] = json.loads(scored.stdout.strip().splitlines()[-1])
    shutil.copyfile(f"predictions/test_{args.primary}.csv", OFFICIAL)
    shutil.copyfile(f"predictions/test_{args.primary}_detail.jsonl", OFFICIAL.with_name("test_predictions_detail.jsonl"))
    append_log({"event": "completed", "primary": args.primary, "results": results})
    print(json.dumps(results, indent=2))
    print(f"\nwrote predictions/test_*.csv, {OFFICIAL}, reports/test_*.json|md and {LOG}.\nNext: git add those files and commit; then python -m scripts.fill_test_results")


if __name__ == "__main__":
    main()
