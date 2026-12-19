"""A fake account that walks the rule forward one day at a time.

Each rule gets its own folder under logs/, so two accounts can run side by side.
Each run reads the newest daily bars and processes only the days its account has
not seen yet. Signals and fake fills are appended to CSV files in that folder.
No broker, no orders, no real money.
"""

import csv
import json
import os
from datetime import date, timedelta

from . import data as data_mod
from . import engine, library, strategies

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_ROOT = os.path.join(ROOT, "logs")

SIGNAL_FIELDS = ["date", "symbol", "action", "reason", "price", "shares", "pnl"]
FILL_FIELDS = ["date", "symbol", "action", "shares", "price", "pnl", "cash_after"]


def _paths(rule_name):
    folder = os.path.join(LOG_ROOT, rule_name)
    return {
        "folder": folder,
        "state": os.path.join(folder, "paper_state.json"),
        "signals": os.path.join(folder, "paper_signals.csv"),
        "fills": os.path.join(folder, "paper_fills.csv"),
        "equity": os.path.join(folder, "paper_equity.csv"),
    }


def _migrate_flat_logs():
    """Move the old logs/paper_* files into the folder of the rule that owns them."""
    old_state = os.path.join(LOG_ROOT, "paper_state.json")
    if not os.path.exists(old_state):
        return
    try:
        with open(old_state) as fh:
            rule_name = json.load(fh).get("rule", "ma_trend")
    except (OSError, ValueError):
        return
    if rule_name not in {cls.name for cls in strategies.STRATEGIES}:
        return
    target = _paths(rule_name)
    if os.path.exists(target["state"]):
        return
    os.makedirs(target["folder"], exist_ok=True)
    for name in ("paper_state.json", "paper_signals.csv", "paper_fills.csv", "paper_equity.csv"):
        old = os.path.join(LOG_ROOT, name)
        if os.path.exists(old):
            os.replace(old, os.path.join(target["folder"], name))


def _rule_class(name):
    for cls in strategies.STRATEGIES:
        if cls.name == name:
            return cls
    raise SystemExit(
        "Unknown rule %r. Choose one of: %s"
        % (name, ", ".join(cls.name for cls in strategies.STRATEGIES))
    )


def _next_day(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return (date(y, m, d) + timedelta(days=1)).isoformat()


def _load_state(path):
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        return json.load(fh)


def _save_state(state, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, path)


def _append_csv(path, fields, rows):
    if not rows:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new_file = not os.path.exists(path)
    with open(path, "a", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def run(cfg, refresh=False, reset=False, verbose=True, rule_name=None):
    paper_cfg = cfg["paper"]
    rule_name = rule_name or paper_cfg["rule"]
    rule_cls = _rule_class(rule_name)
    _migrate_flat_logs()
    paths = _paths(rule_name)

    if reset:
        for path in (paths["state"], paths["signals"], paths["fills"], paths["equity"]):
            if os.path.exists(path):
                os.remove(path)
        print("Reset: removed the %s account logs in logs/%s/." % (rule_name, rule_name))

    state = None if reset else _load_state(paths["state"])
    # States written before the rule was recorded traded the baseline.
    traded = (state or {}).get("rule", "ma_trend")
    if state is not None and traded != rule_name:
        raise SystemExit(
            "This account trades %s, not %s. Run with --reset to start a new account "
            "on %s." % (traded, rule_name, rule_name)
        )

    if verbose:
        print("Loading daily bars (cache folder data/cache/):")
    universe = data_mod.load_universe(cfg, refresh=refresh, verbose=verbose)
    all_days = data_mod.calendar_from(universe)
    symbols = cfg["symbols"]
    settings = cfg["strategy"]
    costs = cfg["costs"]

    if state is None:
        state = {
            "rule": rule_name,
            "start_date": paper_cfg["start_date"],
            "starting_cash": float(paper_cfg["starting_cash"]),
            "cash": float(paper_cfg["starting_cash"]),
            "positions": {},
            "last_date": None,
            "equity": float(paper_cfg["starting_cash"]),
            "last_close": {},
            "closed_trades": [],
        }
        _append_csv(paths["signals"], SIGNAL_FIELDS,
                    [{"date": paper_cfg["start_date"], "symbol": "-", "action": "start",
                      "reason": "paper account opened with ${:,.2f}".format(
                          paper_cfg["starting_cash"]),
                      "price": "", "shares": "", "pnl": ""}])

    start = paper_cfg["start_date"] if state["last_date"] is None else _next_day(state["last_date"])
    days = [d for d in all_days if d >= start]
    if not days:
        print("No new trading days since %s. Run again after the next market close." % state["last_date"])
        return state

    signals = []

    def on_signal(day, symbol, action, reason, price, extra):
        signals.append({
            "date": day, "symbol": symbol, "action": action, "reason": reason,
            "price": "" if price is None else round(price, 2),
            "shares": extra.get("shares", ""),
            "pnl": "" if "pnl" not in extra else round(extra["pnl"], 2),
            "cash": "" if "cash" not in extra else round(extra["cash"], 2),
        })

    series_map = library.build_series({sym: universe[sym] for sym in symbols})
    rule = rule_cls(rule_cls.params)
    sim = engine.PortfolioSim(
        series_map, symbols, all_days, rule, costs, state["cash"],
        position_size_pct=settings["position_size_pct"],
        max_positions=settings["max_positions"],
        target_change_threshold=cfg.get("library", {}).get("target_change_threshold", 0.1),
        allowed_dates=set(days), on_signal=on_signal,
    )
    sim.positions = {sym: dict(pos) for sym, pos in state["positions"].items()}
    # The rule keeps its own memory of what it holds; restore it from the account,
    # so stopping and starting again does not change the positions.
    if hasattr(rule, "held"):
        rule.held = {sym: True for sym in sim.positions}
    if hasattr(rule, "holdings"):
        rule.holdings = set(sim.positions)
        if hasattr(rule, "days_since"):
            rule.days_since = rule.params.get("rebalance_days", 0)
    sim.last_close = dict(state["last_close"])
    sim.equity_points = [(state["last_date"] or start, state["equity"])]

    sim.run()
    equity_points = sim.equity_points[1:]
    closed = sim.closed_trades

    for sym, pos in sim.positions.items():
        pos["last_price"] = sim.last_close.get(sym, pos["last_price"])

    state.update({
        "cash": sim.cash,
        "positions": sim.positions,
        "last_date": equity_points[-1][0] if equity_points else state["last_date"],
        "equity": equity_points[-1][1] if equity_points else state["equity"],
        "last_close": sim.last_close,
        "closed_trades": state["closed_trades"] + closed,
    })
    _save_state(state, paths["state"])

    _append_csv(paths["signals"], SIGNAL_FIELDS, signals)

    fills = [
        {
            "date": s["date"], "symbol": s["symbol"], "action": s["action"],
            "shares": s["shares"], "price": s["price"], "pnl": s["pnl"],
            "cash_after": s["cash"],
        }
        for s in signals if s["action"] in ("buy", "sell")
    ]
    _append_csv(paths["fills"], FILL_FIELDS, fills)

    equity_rows = [{"date": d, "equity": round(v, 2)} for d, v in equity_points]
    _append_csv(paths["equity"], ["date", "equity"], equity_rows)

    if verbose:
        print("\nRule: %s (%s)" % (rule_cls.label, rule_name))
        print("Paper account %s to %s (%d trading days)" % (
            days[0], state["last_date"], len(days)))
        print("Starting cash %s, cash now %s, equity now %s" % (
            "${:,.2f}".format(state["starting_cash"]), "${:,.2f}".format(state["cash"]),
            "${:,.2f}".format(state["equity"])))
        print("Open positions: %s" % (
            ", ".join("%s %d sh" % (s, p["shares"]) for s, p in state["positions"].items()) or "none"))
        print("Signals this run: %d (%d fills)" % (
            len(signals), len([s for s in signals if s["action"] in ("buy", "sell")])))
        print("Logs: logs/%s/ (state, signals, fills, equity)" % rule_name)
        if state["last_date"] < all_days[-1]:
            print("Data ended at %s; the account is now up to date." % all_days[-1])
    return state
