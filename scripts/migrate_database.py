"""Apply ordered PostgreSQL migrations without generating data."""

from __future__ import annotations

from pathlib import Path

from claimguard.db.connection import transaction


def main() -> None:
    migration_dir = Path("sql")
    migrations = sorted(migration_dir.glob("[0-9][0-9][0-9]_*.sql"))
    if not migrations:
        raise SystemExit("no SQL migrations found")
    with transaction() as connection:
        for path in migrations:
            connection.execute(path.read_text(encoding="utf-8"))
            print(f"applied {path.name}")


if __name__ == "__main__":
    main()

