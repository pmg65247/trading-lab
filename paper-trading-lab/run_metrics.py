#!/usr/bin/env python3
"""Print the numbers a trader would look at for any ticker.

    python3 run_metrics.py AAPL
    python3 run_metrics.py NVDA JPM

The ticker does not have to be in the basket. Data comes from the free daily
source and is cached in data/cache/.
"""

import argparse
import sys

from lab import backtest, dashboard


def main():
    parser = argparse.ArgumentParser(description="Ticker metrics and rule reads.")
    parser.add_argument("tickers", nargs="+", help="ticker symbols, for example AAPL")
    parser.add_argument("--verbose", action="store_true", help="show data cache lines")
    args = parser.parse_args()

    cfg = backtest.load_config()
    for ticker in args.tickers:
        try:
            print(dashboard.report_text(ticker, cfg, verbose=args.verbose))
        except Exception as exc:  # keep one bad ticker from stopping the rest
            print("Could not read %s: %s" % (ticker.upper(), exc), file=sys.stderr)
            continue
        print()


if __name__ == "__main__":
    main()
