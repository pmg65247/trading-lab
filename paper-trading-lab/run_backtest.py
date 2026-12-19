#!/usr/bin/env python3
"""Run the strategy library, the trained model and the bars to beat.

    python3 run_backtest.py                  # big data (needs run_data.py --set big)
    python3 run_backtest.py --profile small  # the old ten-stock basket, fast
    python3 run_backtest.py --max-symbols 60 # smaller sample, faster
    python3 run_backtest.py --no-model       # skip the trained model
"""

import argparse
import csv
import os

from lab import backtest, report

ROOT = os.path.dirname(os.path.abspath(__file__))


def write_leaderboard(result, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = [
        "strategy", "universe", "oos_return", "oos_cagr", "oos_max_drawdown",
        "oos_return_per_drawdown", "trades", "wf_return", "wf_cagr", "wf_max_drawdown",
        "fitted", "rank_by_risk", "recent_2022_return",
    ]
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for item in sorted(result["strategies"], key=lambda s: s["ranks"]["risk"]):
            oos = item["stats"]["out_sample"]
            wf = item["wf"]["stats"] if item["wf"] else {}
            writer.writerow(
                {
                    "strategy": item["label"],
                    "universe": item["universe"],
                    "oos_return": round(oos["total_return"], 2),
                    "oos_cagr": round(oos["cagr"], 2),
                    "oos_max_drawdown": round(oos["max_drawdown"], 2),
                    "oos_return_per_drawdown": round(oos["cagr"] / max(abs(oos["max_drawdown"]), 1.0), 2),
                    "trades": len(item["trades"]),
                    "wf_return": round(wf.get("total_return", 0.0), 2),
                    "wf_cagr": round(wf.get("cagr", 0.0), 2),
                    "wf_max_drawdown": round(wf.get("max_drawdown", 0.0), 2),
                    "fitted": item["fitted"],
                    "rank_by_risk": item["ranks"]["risk"],
                    "recent_2022_return": round(item["recent_return"], 2) if item["recent_return"] else "",
                }
            )


def write_trades(result, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = ["symbol", "entry_date", "entry_price", "exit_date", "exit_price", "shares",
              "entry_cost", "proceeds", "pnl", "return_pct", "costs", "reason"]
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        base = result.get("base_rule")
        for trade in (base["trades"] if base else []):
            writer.writerow({k: trade[k] for k in fields})


def main():
    parser = argparse.ArgumentParser(description="Backtest rules and a trained model on daily bars.")
    parser.add_argument("--profile", choices=["small", "big"], default="big")
    parser.add_argument("--max-symbols", type=int, default=0, help="limit the traded universe")
    parser.add_argument("--refresh", action="store_true", help="download fresh bars first")
    parser.add_argument("--no-walk-forward", action="store_true")
    parser.add_argument("--no-model", action="store_true", help="skip the trained model")
    parser.add_argument("--out", default=os.path.join(ROOT, "report.html"))
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    cfg = backtest.load_config()
    print("Profile: %s" % args.profile)
    result = backtest.run(
        cfg, profile=args.profile, refresh=args.refresh, verbose=not args.quiet,
        walk_forward=not args.no_walk_forward, use_model=not args.no_model,
        max_symbols=args.max_symbols or None,
    )

    report_path = report.build(result, args.out)
    write_leaderboard(result, os.path.join(ROOT, "out", "leaderboard.csv"))
    write_trades(result, os.path.join(ROOT, "out", "trades.csv"))

    bh = result["benchmarks"]["bh"]["stats"]
    spy = result["benchmarks"]["spy"]["stats"]
    print("\n%s, %s to %s, start %s, costs %g / %g bps" % (
        result["universe_label"], result["start"], result["end"],
        "${:,.0f}".format(result["cash"]),
        result["costs"]["commission_bps"], result["costs"]["slippage_bps"]))
    print("\nOut-of-sample leaderboard (%s to %s, after costs):" % (
        result["periods"]["out_sample"][0], result["periods"]["out_sample"][1]))
    print("%-36s %10s %8s %8s %8s" % ("Strategy", "Return", "Per yr", "Max DD", "Ret/DD"))
    for item in sorted(result["strategies"], key=lambda s: s["ranks"]["risk"]):
        oos = item["stats"]["out_sample"]
        print("%-36s %9.1f%% %7.1f%% %7.1f%% %8.2f" % (
            item["label"][:36], oos["total_return"], oos["cagr"], oos["max_drawdown"],
            oos["cagr"] / max(abs(oos["max_drawdown"]), 1.0)))
    print("%-36s %9.1f%% %7.1f%% %7.1f%% %8.2f" % (
        "Buy & hold basket (bar to beat)", bh["out_sample"]["total_return"],
        bh["out_sample"]["cagr"], bh["out_sample"]["max_drawdown"],
        bh["out_sample"]["cagr"] / max(abs(bh["out_sample"]["max_drawdown"]), 1.0)))
    print("%-36s %9.1f%% %7.1f%% %7.1f%% %8.2f" % (
        "SPY buy & hold", spy["out_sample"]["total_return"], spy["out_sample"]["cagr"],
        spy["out_sample"]["max_drawdown"],
        spy["out_sample"]["cagr"] / max(abs(spy["out_sample"]["max_drawdown"]), 1.0)))

    model = result.get("model")
    if model:
        acc = model["accuracy"]
        print("\nTrained model: %d rows from %d tickers, trained to %s" % (
            model["train"]["train_rows"], model["train"]["train_symbols"], model["train"]["train_end"]))
        print("  accuracy on unseen years, seen tickers:   %.1f%%  (up %s of the time: %.1f%%)" % (
            acc["seen_tickers"]["accuracy"], "", acc["seen_tickers"]["base_rate"]))
        print("  accuracy on unseen years, unseen tickers: %.1f%%  (up %s of the time: %.1f%%)" % (
            acc["unseen_tickers"]["accuracy"], "", acc["unseen_tickers"]["base_rate"]))
        money = model["money"]["unseen_tickers"]
        print("  money on unseen tickers and unseen years: model %+.1f%%, buy & hold %+.1f%%, SPY %+.1f%%" % (
            money["model"]["total_return"], money["buy_and_hold"]["total_return"], money["spy"]["total_return"]))
        print("  money on seen tickers, unseen years:      model %+.1f%%, buy & hold %+.1f%%" % (
            model["money"]["seen_tickers"]["model"]["total_return"],
            model["money"]["seen_tickers"]["buy_and_hold"]["total_return"]))

    print("\nWalk-forward: best %+.1f%%, basket %+.1f%%, SPY %+.1f%%" % (
        max(s["wf"]["stats"]["total_return"] for s in result["strategies"] if s["wf"]),
        result["benchmarks"]["bh"]["walk_forward"]["total_return"],
        result["benchmarks"]["spy"]["walk_forward"]["total_return"]))
    print("Report: %s" % report_path)
    print("Leaderboard CSV: %s" % os.path.join(ROOT, "out", "leaderboard.csv"))


if __name__ == "__main__":
    main()
