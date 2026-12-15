"""List (or forbid) unfilled ``TODO-FILL`` markers in the documents.

    python -m scripts.check_placeholders            # report only
    python -m scripts.check_placeholders --strict   # exit 1 if any remain (use at the freeze)

Markers look like ``TODO-FILL:llm.acc``. Numbers are filled by ``scripts/fill_test_results.py`` from
``reports/test_*.json``; prose markers must be written by a person. ``docs/team/`` (internal plan)
and ``docs/archive/`` are not scanned.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

MARKER = re.compile(r"TODO-FILL(?::[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*)?")
SKIP = ("docs/team/", "docs/archive/", "_brief/")
PRUNE = {".venv", ".git", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
ROOT = Path(".")


def find_markers(root: Path = ROOT) -> list[tuple[str, int, str]]:
    found = []
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d not in PRUNE)
        for name in sorted(files):
            if not name.endswith(".md"):
                continue
            path = Path(directory) / name
            relative = path.relative_to(root).as_posix()
            if relative.startswith(SKIP):
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                found += [(relative, number, match.group(0)) for match in MARKER.finditer(line)]
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    found = find_markers()
    for relative, number, marker in found:
        print(f"{relative}:{number}: {marker}")
    print(f"{len(found)} placeholder(s) remain")
    if found and args.strict:
        sys.exit(1)


if __name__ == "__main__":
    main()
