"""First-boot setup for a hosted deployment (Render): schema, policy rules, history, DEV trusted context.

    python -m scripts.deploy_bootstrap

Idempotent. Migrations use ``IF NOT EXISTS``; history is generated and loaded only when the
``claims`` table is empty, so a restart does not reload anything. Environment:

    DATABASE_URL   required
    HISTORY_COUNT  HISTORY claims to generate (default 50000; the seed is the committed 20261214)
    WORK_DIR       scratch folder for the generated CSV (default /tmp/claimguard-data)

The trusted context of the DEV evaluation claims is loaded so that a DEV claim from
``data/eval_v2/dev/claims.jsonl`` can be posted to the API as a demo (see docs/deploy.md).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import psycopg


def run(*args: str) -> None:
    print("+ python " + " ".join(args), flush=True)
    subprocess.run([sys.executable, *args], check=True, env={**os.environ, "PYTHONPATH": os.environ.get("PYTHONPATH", "src")})


def wait_for_database(url: str, attempts: int = 30) -> None:
    for attempt in range(1, attempts + 1):
        try:
            with psycopg.connect(url, connect_timeout=5) as connection:
                connection.execute("SELECT 1")
            return
        except psycopg.OperationalError as exc:
            print(f"database not ready ({attempt}/{attempts}): {type(exc).__name__}", flush=True)
            time.sleep(4)
    raise SystemExit("database never became reachable")


def history_loaded(url: str) -> bool:
    with psycopg.connect(url) as connection:
        return connection.execute("SELECT count(*) FROM claims").fetchone()[0] > 0


def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is required")
    wait_for_database(url)
    run("-m", "scripts.migrate_database")
    run("-m", "scripts.load_policy_rules")
    if history_loaded(url):
        print("history already loaded; skipping generation", flush=True)
    else:
        work = Path(os.environ.get("WORK_DIR", "/tmp/claimguard-data"))
        count = os.environ.get("HISTORY_COUNT", "50000")
        run("-m", "scripts.generate_data", "--seed", "20261214", "--history-count", count, "--dev-count", "110", "--test-count", "40", "--output", str(work))
        run("-m", "scripts.load_database", "--split", "HISTORY", "--master", str(work / "private" / "expense_claims.csv"))
    run("-m", "scripts.load_eval_context", "--splits", "dev")
    print("bootstrap complete", flush=True)


if __name__ == "__main__":
    main()
