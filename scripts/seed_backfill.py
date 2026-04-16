"""Seed the database with historical data for all watchlist symbols.

Usage:
    python scripts/seed_backfill.py              # All symbols
    python scripts/seed_backfill.py NVDA NFLX    # Specific symbols
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from trading.ingestion.backfill import backfill_all, backfill_symbol
from trading.storage.db import init_db


def main():
    # Ensure tables exist
    print("Ensuring database schema...")
    init_db()

    symbols = sys.argv[1:] if len(sys.argv) > 1 else None

    if symbols:
        print(f"Backfilling {len(symbols)} symbol(s): {', '.join(symbols)}")
        for symbol in symbols:
            result = backfill_symbol(symbol.upper())
            print(f"  {result['symbol']}: {result['daily']} daily + {result['minute']} minute bars")
    else:
        print("Backfilling all watchlist symbols...")
        results = backfill_all()
        print(f"\nBackfill complete:")
        for r in results:
            print(f"  {r['symbol']}: {r['daily']} daily + {r['minute']} minute bars")
        print(f"\nTotal: {sum(r['daily'] for r in results)} daily + "
              f"{sum(r['minute'] for r in results)} minute bars")


if __name__ == "__main__":
    main()
