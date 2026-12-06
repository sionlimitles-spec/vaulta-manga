"""Apply recap migrations to the configured Postgres database.

Usage (from backend/):
    python scripts/migrate.py "$DATABASE_URL_UNPOOLED"

Run this from any Linux environment (CI, Vercel Sandbox, local non-Termux).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(
    os.environ.get(
        "MIGRATIONS_DIR",
        Path(__file__).resolve().parent.parent / "app" / "recap" / "migrations",
    )
)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: migrate.py <database_url>", file=sys.stderr)
        return 2
    database_url = sys.argv[1].strip()
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        print("no migrations found", file=sys.stderr)
        return 1
    with psycopg.connect(database_url, autocommit=True) as conn:
        for path in files:
            sql = path.read_text(encoding="utf-8")
            conn.execute(sql)
            print(f"applied {path.name}")
    print("migrations complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
