"""Generate twice in temporary directories and compare deterministic core hashes."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from scripts.generate_data import generate


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    project_root = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="claimguard-repro-a-") as first, tempfile.TemporaryDirectory(prefix="claimguard-repro-b-") as second:
        roots = [Path(first), Path(second)]
        for root in roots:
            generate(project_root, root, 20261214, 50_000, 110, 40)
        relative_paths = [Path("private/expense_claims.csv"), Path("split_assignments.csv"), Path("dev/claims.jsonl"), Path("test/claims.jsonl")]
        matches = {path.as_posix(): sha256(roots[0] / path) == sha256(roots[1] / path) for path in relative_paths}
        if not all(matches.values()):
            raise SystemExit("reproducibility check failed")
        print(json.dumps({"reproducible": True, "matched_artifacts": len(matches)}, sort_keys=True))


if __name__ == "__main__":
    main()
