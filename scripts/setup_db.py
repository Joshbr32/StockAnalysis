"""Initialize the database — create all tables and TimescaleDB hypertables.

Run this once before first use, or any time the schema changes.
Safe to re-run (all CREATE statements use IF NOT EXISTS).

Usage:
    python scripts/setup_db.py
"""

import sys
from pathlib import Path

# Ensure the trading package is importable from the scripts/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from trading.storage.db import init_db


def main():
    print("Initializing database schema...")
    init_db()
    print("Database initialized successfully.")


if __name__ == "__main__":
    main()
