"""Run strategies on the same data, then test them again walk-forward.

Walk-forward: choose settings on an earlier stretch, trade the next stretch,
roll forward, repeat. Each parameter set is run once over the whole history and
its windows are sliced from that run, so the settings are still chosen only on
the earlier data.
"""

from . import engine, metrics
from .views import Series


def build_series(bars_map):
    return {symbol: Series(symbol, bars) for symbol, bars in bars_map.items()}


def run_instance(series_map, symbols, calendar, strategy, cfg, start, end,
                 position_size_pct=None, max_positions=None):
    days = [d for d in calendar if start <= d <= end]
    if not days:
        return None
    sim = engine.PortfolioSim(
        series_map,
        symbols,
        days,
        strategy,
        cfg["costs"],
        cfg["starting_cash"],
        position_size_pct=(cfg["strategy"]["position_size_pct"]
                           if position_size_pct is None else position_size_pct),
        max_positions=(cfg["strategy"]["max_positions"]
                       if max_positions is None else max_positions),
        target_change_threshold=cfg["library"]["target_change_threshold"],
    )
    sim.run()
    return sim


def run_strategy(series_map, symbols, calendar, strategy_cls, params, cfg, start, end):
    return run_instance(series_map, symbols, calendar, strategy_cls(params), cfg, start, end)


def score(stats):
    """Return per unit of risk: return per year divided by worst drawdown."""
    return stats["cagr"] / max(abs(stats["max_drawdown"]), 1.0)


def unique_params(strategy_cls):
    seen = []
    for params in [strategy_cls.params] + list(strategy_cls.grid):
        if params not in seen:
            seen.append(dict(params))
    return seen


def make_folds(start, end, cfg):
    first_year = int(start[:4])
    last_year = int(end[:4])
    is_years = cfg["library"]["walk_forward"]["in_sample_years"]
    oos_years = cfg["library"]["walk_forward"]["out_sample_years"]
    folds = []
    year = first_year
    while year + is_years <= last_year:
        is_start = "%d-01-01" % year
        is_end = "%d-12-31" % (year + is_years - 1)
        oos_start = "%d-01-01" % (year + is_years)
        oos_end = "%d-12-31" % (year + is_years + oos_years - 1)
        if oos_start > end:
            break
        folds.append((is_start, is_end, oos_start, min(oos_end, end)))
        year += oos_years
    return folds


def slice_points(curve, start, end):
    return [(d, v) for d, v in curve if start <= d <= end]


def stitch_windows(curve, windows, starting_cash):
    """Chain the given date windows of a curve into one run, as if money moved with it."""
    running = starting_cash
    out = []
    for start, end in windows:
        window = slice_points(curve, start, end)
        if not window:
            continue
        base = window[0][1] or running
        for day, value in window:
            out.append((day, running * value / base))
        running = out[-1][1]
    return out


def walk_forward(series_map, symbols, calendar, strategy_cls, cfg, bh_curve, start, end):
    cash = cfg["starting_cash"]
    runs = {}
    for params in unique_params(strategy_cls):
        runs[tuple(sorted(params.items()))] = (
            params,
            run_instance(series_map, symbols, calendar, strategy_cls(params), cfg, start, end),
        )

    folds = make_folds(start, end, cfg)
    stitched = []
    trades = []
    picks = []
    bh_running = cash
    bh_stitched = []
    for is_start, is_end, oos_start, oos_end in folds:
        best = None
        for key, (params, sim) in runs.items():
            window = slice_points(sim.equity_points, is_start, is_end)
            if not window:
                continue
            stats = metrics.summarise(window, [], "is", window[0][1])
            value = score(stats)
            if best is None or value > best[0]:
                best = (value, params, stats, sim)
        if best is None:
            continue
        _, chosen, is_stats, sim = best
        oos_curve = slice_points(sim.equity_points, oos_start, oos_end)
        if oos_curve:
            base = oos_curve[0][1] or cash
            stitched.extend((day, cash * value / base) for day, value in oos_curve)
            cash = stitched[-1][1]
        trades.extend(
            t for t in sim.closed_trades if oos_start <= t["exit_date"] <= oos_end
        )
        bh_window = slice_points(bh_curve, oos_start, oos_end)
        if bh_window:
            b0 = bh_window[0][1] or cash
            bh_stitched.extend((day, bh_running * value / b0) for day, value in bh_window)
            bh_running = bh_stitched[-1][1]
        picks.append(
            {
                "in_sample": "%s..%s" % (is_start, is_end),
                "out_of_sample": "%s..%s" % (oos_start, oos_end),
                "params": chosen,
                "in_sample_return": is_stats["total_return"],
                "out_of_sample_return": metrics.total_return(oos_curve),
            }
        )

    stats = metrics.summarise(stitched, trades, "walk_forward", cfg["starting_cash"])
    bh_stats = metrics.summarise(bh_stitched, [], "walk_forward_bh", cfg["starting_cash"])
    return {
        "stats": stats,
        "bh": bh_stats,
        "curve": stitched,
        "bh_curve": bh_stitched,
        "folds": picks,
        "trades": trades,
    }


def summarise_single(sim, cfg, periods):
    out = {}
    for period, (start, end) in periods.items():
        curve = slice_points(sim.equity_points, start, end)
        if not curve:
            continue
        period_trades = [t for t in sim.closed_trades if start <= t["entry_date"] <= end]
        base = cfg["starting_cash"] if period == "full" else curve[0][1]
        out[period] = metrics.summarise(curve, period_trades, period, base)
    return out
