"""Seed the database with historical bar data from Alpaca.

Runs the full backfill pipeline (7 years daily + 2 years minute) for
the specified symbols, or the entire watchlist if no arguments given.

Usage:
    python scripts/seed_backfill.py              # All 12 watchlist symbols
    python scripts/seed_backfill.py NVDA NFLX    # Specific symbols only
"""

import sys
from pathlib import Path

# Ensure the trading package is importable from the scripts/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from trading.ingestion.backfill import backfill_all, backfill_symbol
from trading.storage.db import init_db


def main():
    # Ensure tables exist before inserting data
    print("Ensuring database schema is up to date...")
    init_db()

    # Parse CLI arguments: specific symbols or entire watchlist
    symbols = [s.upper() for s in sys.argv[1:]] if len(sys.argv) > 1 else None

    if symbols:
        print(f"Backfilling {len(symbols)} symbol(s): {', '.join(symbols)}")
        for symbol in symbols:
            result = backfill_symbol(symbol)
            print(f"  {result['symbol']}: {result['daily']} daily + {result['minute']} minute bars")
    else:
        print("Backfilling all watchlist symbols...")
        results = backfill_all()
        print("\nBackfill complete:")
        for r in results:
            print(f"  {r['symbol']}: {r['daily']} daily + {r['minute']} minute bars")
        print(
            f"\nTotal: {sum(r['daily'] for r in results)} daily + "
            f"{sum(r['minute'] for r in results)} minute bars"
        )


if __name__ == "__main__":
    main()
