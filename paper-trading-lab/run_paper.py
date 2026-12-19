#!/usr/bin/env python3
"""Walk the paper account forward on the newest daily bars.

    python3 run_paper.py                          # rule from config.json (dual momentum)
    python3 run_paper.py --rule ma_trend          # baseline account, own logs/ma_trend/ folder
    python3 run_paper.py --refresh                # download fresh bars first
    python3 run_paper.py --reset                  # start that rule's account over
"""

import argparse

from lab import backtest, paper


def main():
    parser = argparse.ArgumentParser(description="Advance the paper-trading account.")
    parser.add_argument("--refresh", action="store_true", help="download fresh bars instead of using the cache")
    parser.add_argument("--reset", action="store_true",
                        help="start that rule's account over from config.json")
    parser.add_argument("--rule", default=None, metavar="NAME",
                        help="rule to trade, e.g. dual_momentum or ma_trend "
                             "(default: paper.rule in config.json)")
    args = parser.parse_args()

    cfg = backtest.load_config()
    paper.run(cfg, refresh=args.refresh, reset=args.reset, rule_name=args.rule)


if __name__ == "__main__":
    main()
