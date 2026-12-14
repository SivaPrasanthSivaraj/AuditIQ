"""Create or verify a hash manifest for the independently labelled TEST split."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _commit(project_root: Path) -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=project_root, check=True, capture_output=True, text=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "NO_GIT_REPOSITORY"


def build_manifest(project_root: Path, output_root: Path, policy_path: Path) -> dict[str, object]:
    labels = output_root / "private" / "test_labels.jsonl"
    label_count = sum(1 for _ in labels.open("r", encoding="utf-8"))
    if label_count != 40:
        raise ValueError("seal requires exactly 40 independently reviewed TEST labels")
    test_files = sorted((output_root / "test").rglob("*"))
    files = [path for path in test_files if path.is_file()]
    master = output_root / "private" / "expense_claims.csv"
    history_digest = hashlib.sha256()
    with master.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["dataset_split"] == "HISTORY":
                history_digest.update("|".join(row[key] for key in ("claim_id", "employee_id", "bill_date", "invoice_number", "total_amount", "history_status")).encode())
    return {
        "schema_version": 1,
        "created_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds"),
        "commit": _commit(project_root),
        "seed": 20261214,
        "test_count": 40,
        "policy": {"path": policy_path.as_posix(), "sha256": _sha256(policy_path)},
        "split_assignment_sha256": _sha256(output_root / "split_assignments.csv"),
        "private_labels_sha256": _sha256(labels),
        "private_master_sha256": _sha256(master),
        "history_fixture_sha256": history_digest.hexdigest(),
        "test_files": {path.resolve().relative_to(project_root.resolve()).as_posix(): _sha256(path) for path in files},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", type=Path, default=Path("policies/v1.yaml"))
    parser.add_argument("--output", type=Path, default=Path("data/generated"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    project_root = Path.cwd()
    manifest_path = Path("data/manifests/test_seal.json")
    if args.verify:
        stored = json.loads(manifest_path.read_text(encoding="utf-8"))
        current = build_manifest(project_root, args.output, args.policy)
        for volatile in ("created_at",):
            current[volatile] = stored[volatile]
        if current != stored:
            raise SystemExit("seal verification failed: generated inputs differ from manifest")
        print(json.dumps({"verified": True, "test_count": stored["test_count"], "files": len(stored["test_files"])}, sort_keys=True))
        return
    manifest = build_manifest(project_root, args.output, args.policy)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"sealed": True, "test_count": manifest["test_count"], "files": len(manifest["test_files"])}, sort_keys=True))


if __name__ == "__main__":
    main()
