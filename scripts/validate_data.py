"""Validate generated Phase 1 data without displaying held-out labels."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from claimguard.generation.validation import validate_dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/generated"))
    args = parser.parse_args()
    result = validate_dataset(Path.cwd(), args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

