"""Initialize the database — create tables and hypertables."""

import sys
from pathlib import Path

# Add src to path so trading package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from trading.storage.db import init_db


def main():
    print("Initializing database...")
    init_db()
    print("Database initialized successfully.")


if __name__ == "__main__":
    main()
