"""Run the rules, the trained model and the bars to beat, on one data set."""

import json
import os
from datetime import date, timedelta

from . import data as data_mod
from . import engine, library, metrics
from . import model as model_mod
from .strategies import all_strategies
from .views import Series

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config.json")


def load_config(path=CONFIG_PATH):
    with open(path) as fh:
        cfg = json.load(fh)
    if not cfg.get("strategy") or not cfg.get("costs"):
        raise SystemExit("config.json must contain 'strategy' and 'costs'")
    if cfg["costs"]["commission_bps"] == 0 and cfg["costs"]["slippage_bps"] == 0:
        print("WARNING: costs are set to zero. Any result is a comparison, not a realistic result.")
    return cfg


def _day_after(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return (date(y, m, d) + timedelta(days=1)).isoformat()


def spread_pick(symbols, limit):
    """Take a spread across the list, not the first N names."""
    if not limit or len(symbols) <= limit:
        return list(symbols)
    step = len(symbols) / float(limit)
    picked = [symbols[int(i * step)] for i in range(limit)]
    out = []
    for symbol in picked:
        if symbol not in out:
            out.append(symbol)
    return out


def _stats_for(sim, cfg, periods):
    return library.summarise_single(sim, cfg, periods) if sim else {}


def _train(cfg, market_trend, excluded, verbose=True):
    """Train on every cached symbol except the holdout group, older years only."""
    mc = cfg["model"]
    symbols = [s for s in data_mod.big_universe(cfg) if s not in set(excluded)]
    limit = int(cfg["model"].get("train_symbol_limit") or 0)
    rows, labels = [], []
    used = []
    for symbol in symbols:
        if limit and len(used) >= limit:
            break
        bars = data_mod.read_cache(symbol)
        if len(bars) < 500:
            continue
        series = Series(symbol, bars)
        r, l, _ = model_mod.build_rows(
            series, None, market_trend, cfg["start_date"], mc["train_end"],
            mc["sample_step"], mc["label_days"],
        )
        if len(r) < 30:
            continue
        rows.extend(r)
        labels.extend(l)
        used.append(symbol)
        if verbose and len(used) % 100 == 0:
            print("    training rows from %d symbols, %d rows" % (len(used), len(rows)))
    return rows, labels, used


def _rows_between(series_map, market_trend, start, end, cfg, step=5):
    mc = cfg["model"]
    rows, labels, groups = [], [], []
    for symbol, series in series_map.items():
        r, l, d = model_mod.build_rows(
            series, None, market_trend, start, end, step, mc["label_days"]
        )
        rows.extend(r)
        labels.extend(l)
        groups.extend([symbol] * len(r))
    return rows, labels, groups


def run(cfg, profile="big", refresh=False, verbose=True, walk_forward=True,
        use_model=True, max_symbols=None):
    cfg = dict(cfg)
    prof = cfg["profiles"][profile]
    start = prof["start_date"]
    split = prof["in_sample_end"]
    cfg["start_date"] = start
    cfg["in_sample_end"] = split
    cash = float(cfg["starting_cash"])

    # ---- universe and data
    if profile == "small":
        traded = list(cfg["symbols"])
        sectors = list(cfg["sectors"])
        universe_label = "the ten-stock basket"
        pool = list(cfg["symbols"])
    else:
        all_symbols = data_mod.big_universe(cfg)
        limit = max_symbols or cfg["universe"]["big_max_symbols"]
        stocks = [s for s in all_symbols if s not in cfg["universe"]["etfs"]]
        traded = spread_pick(stocks, limit)
        for symbol in ("KO", "PG"):  # the pairs rule needs both legs in the sample
            if symbol not in traded:
                traded.append(symbol)
        sectors = list(cfg["sectors"])
        universe_label = "%d stocks from the S&P 500 list" % len(traded)
        pool = all_symbols

    sp500 = cfg["index_symbol"]
    to_load = []
    for symbol in traded + sectors + [sp500]:
        if symbol not in to_load:
            to_load.append(symbol)
    bars_map = data_mod.load_universe(cfg, to_load, refresh=refresh, verbose=verbose and profile == "small")
    calendar_all = [d for d in data_mod.calendar_from({sp500: bars_map[sp500]})]
    end = cfg.get("end_date") or calendar_all[-1]
    cfg["end_date"] = end
    calendar = [d for d in calendar_all if start <= d <= end]

    series_map = library.build_series({s: bars_map[s] for s in traded + sectors + [sp500]
                                      if s in bars_map})
    basket_map = {s: series_map[s] for s in traded}
    sector_map = {s: series_map[s] for s in sectors if s in series_map}
    spy_map = {sp500: series_map[sp500]}

    periods = {
        "full": (start, end),
        "in_sample": (start, split),
        "out_sample": (_day_after(split), end),
    }
    recent_window = ("2022-01-01", end)

    # ---- bars to beat
    bh_curve, _ = engine.buy_and_hold(basket_map, traded, calendar, cfg["costs"], cash)
    spy_curve, _ = engine.buy_and_hold(spy_map, [sp500], calendar, cfg["costs"], cash)

    def bench_stats(curve):
        out = {}
        for period, (p_start, p_end) in periods.items():
            sliced = metrics.slice_series(curve, p_start, p_end)
            if not sliced:
                continue
            base = cash if period == "full" else sliced[0][1]
            out[period] = metrics.summarise(sliced, [], period, base)
        return out

    benchmarks = {
        "bh": {"curve": bh_curve, "stats": bench_stats(bh_curve)},
        "spy": {"curve": spy_curve, "stats": bench_stats(spy_curve)},
    }
    bh_years = benchmarks["bh"]["stats"]["full"]["years"]

    fold_windows = [(f[2], f[3]) for f in library.make_folds(start, end, cfg)]
    for key in ("bh", "spy"):
        curve = library.stitch_windows(benchmarks[key]["curve"], fold_windows, cash)
        benchmarks[key]["walk_forward"] = metrics.summarise(curve, [], "wf", cash)
        benchmarks[key]["walk_forward_curve"] = curve

    # ---- the nine rules
    strategies = []
    for cls in all_strategies():
        is_sector = cls.universe == "sectors"
        universe_map = sector_map if is_sector else basket_map
        symbols = [s for s in (sectors if is_sector else traded) if s in universe_map]
        if not symbols:
            continue
        if verbose:
            print("  rule: %s" % cls.label)
        sim = library.run_instance(universe_map, symbols, calendar, cls(cls.params), cfg, start, end)
        stats = _stats_for(sim, cfg, periods)
        wf = library.walk_forward(universe_map, symbols, calendar, cls, cfg, bh_curve, start, end) \
            if walk_forward else None

        oos = stats.get("out_sample", {})
        bh_oos = benchmarks["bh"]["stats"]["out_sample"]
        oos_beats_bh = bool(oos and oos["total_return"] > bh_oos["total_return"])
        wf_beats_bh = bool(wf and wf["stats"]["total_return"] > wf["bh"]["total_return"])
        years = stats["full"]["years"]
        strategies.append(
            {
                "cls": cls,
                "name": cls.name,
                "label": cls.label,
                "universe": cls.universe,
                "note": cls.note,
                "params": cls.params,
                "grid": cls.grid,
                "curve": sim.equity_points,
                "trades": sim.closed_trades,
                "exposure": [v for _, v in sim.exposure_points],
                "stats": stats,
                "wf": wf,
                "fitted": oos_beats_bh and not wf_beats_bh,
                "year_wins": [y for y in sorted(years) if years[y] > bh_years.get(y, 0.0)],
                "year_losses": [y for y in sorted(years) if years[y] <= bh_years.get(y, 0.0)],
                "recent_return": None,
            }
        )

    # Fresh $100,000 at the start of the recent window, so the small-sample and
    # big-sample columns compare the same thing.
    recent_days = [d for d in calendar if recent_window[0] <= d <= recent_window[1]]
    for item in strategies:
        cls = item["cls"]
        universe_map = sector_map if cls.universe == "sectors" else basket_map
        symbols = [s for s in (sectors if cls.universe == "sectors" else traded) if s in universe_map]
        sim = library.run_instance(universe_map, symbols, recent_days, cls(cls.params), cfg,
                                   recent_window[0], recent_window[1])
        item["recent_return"] = metrics.total_return(sim.equity_points) if sim else None
    recent_bh, _ = engine.buy_and_hold(basket_map, traded, recent_days, cfg["costs"], cash)
    benchmarks["bh"]["recent_fresh"] = metrics.total_return(recent_bh)

    ranked = [s for s in strategies if s["stats"].get("out_sample")]
    ranked.sort(key=lambda s: s["stats"]["out_sample"]["cagr"]
                / max(abs(s["stats"]["out_sample"]["max_drawdown"]), 1.0), reverse=True)
    by_return = sorted(ranked, key=lambda s: s["stats"]["out_sample"]["total_return"], reverse=True)
    by_drawdown = sorted(ranked, key=lambda s: s["stats"]["out_sample"]["max_drawdown"], reverse=True)
    for position, item in enumerate(ranked, 1):
        item["ranks"] = {
            "risk": position,
            "return": by_return.index(item) + 1,
            "drawdown": by_drawdown.index(item) + 1,
        }

    # ---- the model
    model_result = None
    if use_model:
        model_result = _run_model(
            cfg, series_map, traded, spy_map, sp500, calendar, periods, benchmarks,
            baseline_cls=strategies[0]["cls"] if strategies else None, cash=cash, verbose=verbose,
        )

    small_sample = None
    if profile == "big":
        small_sample = _small_sample_compare(cfg, recent_window)

    return {
        "profile": profile,
        "config": cfg,
        "calendar": calendar,
        "start": start,
        "end": end,
        "split": split,
        "periods": periods,
        "recent_window": recent_window,
        "cash": cash,
        "costs": cfg["costs"],
        "settings": cfg["strategy"],
        "universe_label": universe_label,
        "traded_symbols": traded,
        "holdout_symbols": (model_result or {}).get("holdout_symbols", []),
        "sector_symbols": sectors,
        "loaded_symbols": len(bars_map),
        "data_report": data_mod.REPORT_PATH,
        "benchmarks": benchmarks,
        "strategies": strategies,
        "base_rule": strategies[0] if strategies else None,
        "bh_years": bh_years,
        "model": model_result,
        "small_sample": small_sample,
    }


def endpoints_return(curve, window):
    pts = metrics.slice_series(curve, window[0], window[1])
    if len(pts) < 2:
        return None
    return (pts[-1][1] / pts[0][1] - 1.0) * 100.0


def _run_model(cfg, series_map, traded, spy_map, sp500, calendar, periods, benchmarks,
               baseline_cls, cash, verbose):
    mc = cfg["model"]
    spy_series = spy_map[sp500]
    sma = spy_series.sma(200)
    market_trend = {spy_series.dates[i]: spy_series.close[i] / sma[i] - 1.0
                    for i in range(len(sma)) if sma[i]}

    holdout = traded[:: cfg["universe"]["holdout_every"]]
    if verbose:
        print("  model: %d holdout tickers kept out of training" % len(holdout))

    rows, labels, used = _train(cfg, market_trend, holdout, verbose=verbose)
    if len(rows) < 2000:
        return None
    trained = model_mod.train(
        rows, labels, epochs=mc["epochs"], learning_rate=mc["learning_rate"],
        l2=mc["l2"], batch=mc.get("batch", 256),
    )
    train_acc = model_mod.accuracy(trained, rows[:5000], labels[:5000])
    trained.meta = {
        "train_rows": len(rows),
        "train_symbols": len(used),
        "train_start": cfg["start_date"],
        "train_end": mc["train_end"],
        "holdout_symbols": holdout,
    }

    holdout_map = {s: series_map[s] for s in holdout}
    seen_map = {s: series_map[s] for s in traded if s not in set(holdout)}

    # predictions and accuracy on the years after training
    predictions = model_mod.predictions_for(series_map, trained, "2013-01-01", cfg["end_date"], market_trend)
    acc_rows = {}
    for name, subset in (("unseen_tickers", holdout_map), ("seen_tickers", seen_map)):
        r, l, g = _rows_between(subset, market_trend, "2017-01-01", cfg["end_date"], cfg)
        acc_rows[name] = model_mod.accuracy(trained, r, l)
        acc_rows[name]["symbols"] = len(subset)
    valid_rows, valid_labels, _ = _rows_between(seen_map, market_trend, "2013-01-01", mc["validation_end"], cfg)
    validation_accuracy = model_mod.accuracy(trained, valid_rows, valid_labels)

    # The model holds every name it likes at equal weight, so it is fully invested
    # when every signal is on. That is the fair way to compare it with buy-and-hold.
    model_size = 100.0 / max(len(seen_map), 1)
    model_slots = len(seen_map)

    # choose the threshold on validation years only
    scores = []
    chosen = None
    for threshold in mc["thresholds"]:
        rule = model_mod.ModelRule(predictions, threshold, mc["hold_days"])
        sim = library.run_instance(seen_map, list(seen_map), calendar, rule, cfg,
                                   cfg["start_date"], mc["validation_end"],
                                   position_size_pct=model_size, max_positions=model_slots)
        if sim is None:
            continue
        curve = metrics.slice_series(sim.equity_points, "2013-01-01", mc["validation_end"])
        stats = metrics.summarise(curve, [], "validation", curve[0][1]) if curve else None
        value = library.score(stats) if stats else 0.0
        scores.append({"threshold": threshold, "return": stats["total_return"] if stats else 0.0, "score": value})
        if chosen is None or value > chosen[0]:
            chosen = (value, threshold)
    threshold = chosen[1] if chosen else 0.55

    # money results on the test years
    oos_window = (periods["out_sample"][0], periods["out_sample"][1])
    money = {}
    curves = {}
    for name, subset in (("unseen_tickers", holdout_map), ("seen_tickers", seen_map)):
        symbols = list(subset)
        model_rule = model_mod.ModelRule(predictions, threshold, mc["hold_days"])
        model_sim = library.run_instance(
            subset, symbols, calendar, model_rule, cfg, oos_window[0], oos_window[1],
            position_size_pct=100.0 / max(len(symbols), 1), max_positions=len(symbols),
        )
        base_sim = None
        if baseline_cls is not None:
            base_sim = library.run_instance(
                subset, symbols, calendar, baseline_cls(baseline_cls.params), cfg,
                oos_window[0], oos_window[1],
            )
        bh_curve, _ = engine.buy_and_hold(subset, symbols, calendar, cfg["costs"], cash)
        model_stats = metrics.summarise(model_sim.equity_points, model_sim.closed_trades, "oos", cash)
        bh_sliced = metrics.slice_series(bh_curve, oos_window[0], oos_window[1])
        base_stats = metrics.summarise(base_sim.equity_points, base_sim.closed_trades, "oos", cash) if base_sim else None
        bh_stats = metrics.summarise(bh_sliced, [], "oos", bh_sliced[0][1])
        spy_sliced = metrics.slice_series(benchmarks["spy"]["curve"], oos_window[0], oos_window[1])
        spy_stats = metrics.summarise(spy_sliced, [], "oos", spy_sliced[0][1])
        money[name] = {
            "model": model_stats,
            "baseline": base_stats,
            "buy_and_hold": bh_stats,
            "spy": spy_stats,
            "symbols": len(symbols),
            "trades": len(model_sim.closed_trades),
        }
        curves[name] = {
            "model": model_sim.equity_points,
            "baseline": base_sim.equity_points if base_sim else [],
            "buy_and_hold": bh_sliced,
        }

    return {
        "coefficients": trained.coefficients(),
        "threshold": threshold,
        "threshold_scores": scores,
        "accuracy": {
            "train_sample": train_acc,
            "validation": validation_accuracy,
            "unseen_tickers": acc_rows["unseen_tickers"],
            "seen_tickers": acc_rows["seen_tickers"],
        },
        "train": trained.meta,
        "holdout_symbols": holdout,
        "money": money,
        "curves": curves,
        "model_path": trained.save(),
        "spy_stats": benchmarks["spy"]["stats"],
    }


def _small_sample_compare(cfg, window):
    """The same rules on the old ten-stock basket, over the same recent window.

    This is the like-for-like check for "did the bigger sample change the answer".
    """
    symbols = list(cfg["symbols"])
    sp500 = cfg["index_symbol"]
    try:
        bars = data_mod.load_universe(cfg, symbols + [sp500], verbose=False)
    except data_mod.DataError:
        return None
    series_map = library.build_series({s: bars[s] for s in symbols})
    calendar = [d for d in data_mod.calendar_from({sp500: bars[sp500]}) if window[0] <= d <= window[1]]
    out = {}
    for cls in all_strategies():
        if cls.universe != "basket":
            continue
        sim = library.run_instance(series_map, symbols, calendar, cls(cls.params), cfg, window[0], window[1])
        if sim is not None:
            out[cls.name] = metrics.total_return(sim.equity_points)
    bh_curve, _ = engine.buy_and_hold(series_map, symbols, calendar, cfg["costs"], cfg["starting_cash"])
    out["buy_and_hold"] = metrics.total_return(bh_curve)
    return out
