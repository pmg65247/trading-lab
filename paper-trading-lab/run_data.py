#!/usr/bin/env python3
"""Download and cache daily bars.

    python3 run_data.py --set small        # the 10 stocks + SPY, fast
    python3 run_data.py --set big          # ~500 US stocks, 5 funds, 15 other markets
    python3 run_data.py --set big --limit 150 --offset 150   # continue a long load
    python3 run_data.py --list-only        # just refresh the S&P 500 ticker list

A bulk load writes data/load_report.txt. Run the big load in pieces if your
terminal has a time limit: cached symbols are skipped, so it resumes.
"""

import argparse
import os
import sys

from lab import backtest, data

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    parser = argparse.ArgumentParser(description="Download daily bars into data/cache/.")
    parser.add_argument("--set", choices=["small", "big"], default="small",
                        help="small set (fast) or big set (several hundred tickers)")
    parser.add_argument("--limit", type=int, default=0, help="stop after this many symbols")
    parser.add_argument("--offset", type=int, default=0, help="skip this many symbols")
    parser.add_argument("--refresh", action="store_true", help="download again even if cached")
    parser.add_argument("--refresh-list", action="store_true", help="download the S&P 500 list again")
    parser.add_argument("--delay", type=float, default=None, help="seconds between downloads")
    parser.add_argument("--start-year", type=int, default=None, help="first year to download")
    parser.add_argument("--list-only", action="store_true", help="only refresh the ticker list")
    args = parser.parse_args()

    cfg = backtest.load_config()
    start_year = args.start_year or cfg.get("data", {}).get("start_year", 1998)
    delay = args.delay if args.delay is not None else cfg.get("data", {}).get("delay_seconds", 0.35)

    if args.list_only:
        symbols = data.sp500_symbols(refresh=True)
        print("S&P 500 list: %d symbols in %s" % (len(symbols), data.UNIVERSE_PATH))
        return

    if args.set == "small":
        symbols = [cfg["index_symbol"]] + list(cfg["symbols"])
    else:
        try:
            symbols = data.big_universe(cfg, refresh_list=args.refresh_list)
        except data.DataError as exc:
            print("Could not get the big universe: %s" % exc)
            print("Falling back to the small set.")
            symbols = [cfg["index_symbol"]] + list(cfg["symbols"])
        if not args.refresh_list and not os.path.exists(data.UNIVERSE_PATH):
            print("Note: the ticker list was fetched fresh.")

    symbols = symbols[args.offset:]
    if args.limit:
        symbols = symbols[: args.limit]

    print("Fetching %d symbols from %d (delay %.2fs)" % (len(symbols), start_year, delay))
    result = data.fetch_many(
        symbols, start_year=start_year, delay=delay,
        retries=cfg.get("data", {}).get("retries", 3),
        report_path=data.REPORT_PATH,
    )
    print("\nLoaded now: %d, already cached: %d, failed: %d" % (
        len(result["loaded"]), len(result["cached"]), len(result["failed"])))
    print("Report: %s" % data.REPORT_PATH)
    if result["failed"]:
        print("Failed: %s" % ", ".join(symbol for symbol, _ in result["failed"]))
    print("Cached tickers: %d" % len(os.listdir(data.CACHE_DIR)))


if __name__ == "__main__":
    sys.exit(main())
