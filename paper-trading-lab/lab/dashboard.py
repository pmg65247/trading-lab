"""Plain numbers for any ticker: indicators, and each rule's current read.

The read is what the rule would hold after today's close: BUY means it was flat
and now wants the stock, HOLD means it already wanted it, SELL means it is
leaving, FLAT means it is not interested. No rule sees tomorrow's bar.
"""

from . import data as data_mod
from . import library
from .strategies import all_strategies
from .views import UniverseView


def _label_rsi(value):
    if value is None:
        return "no data"
    if value < 30:
        return "oversold"
    if value < 45:
        return "weak"
    if value < 55:
        return "neutral"
    if value < 70:
        return "strong"
    return "overbought"


def _label_trend(view):
    fast = view.sma(50)
    slow = view.sma(200)
    if fast is None or slow is None:
        return "not enough history for a 200-day average"
    if view.close > fast > slow:
        return "up (price above the 50-day, 50-day above the 200-day)"
    if view.close < fast < slow:
        return "down (price below the 50-day, 50-day below the 200-day)"
    if fast > slow:
        return "up but mixed (50-day above the 200-day, price has slipped below one of them)"
    return "down but mixed (50-day below the 200-day)"


def _distance(price, level):
    if level is None or level == 0:
        return None
    return (price / level - 1.0) * 100.0


def indicators(symbol, cfg, series_map, verbose=False):
    series = series_map.get(symbol)
    if series is None:
        return None
    i = len(series.dates) - 1
    view = UniverseView(series_map, [symbol], series.dates[i]).at(symbol)
    if view is None:
        return None
    atr = view.atr(14)
    return {
        "symbol": symbol,
        "date": view.date,
        "close": view.close,
        "change_1d": view.pct_return(1),
        "trend": _label_trend(view),
        "sma20": view.sma(20),
        "sma50": view.sma(50),
        "sma200": view.sma(200),
        "dist20": _distance(view.close, view.sma(20)),
        "dist50": _distance(view.close, view.sma(50)),
        "dist200": _distance(view.close, view.sma(200)),
        "rsi14": view.rsi(14),
        "rsi_label": _label_rsi(view.rsi(14)),
        "atr14": atr,
        "atr_pct": (atr / view.close * 100.0) if atr and view.close else None,
        "vol20": view.volatility(20),
        "vol60": view.volatility(60),
        "ret63": view.pct_return(63),
        "ret126": view.pct_return(126),
        "ret252": view.pct_return(252),
        "view": view,
    }


def strategy_reads(symbol, cfg, series_map):
    """Run each rule over history up to today and report its current target."""
    out = []
    for cls in all_strategies():
        scope = getattr(cls, "scope", "per_symbol")
        if scope == "per_symbol":
            symbols = [symbol]
        elif cls.universe == "sectors":
            symbols = list(cfg.get("sectors", []))
        else:
            symbols = list(cfg["symbols"])
        if symbol not in symbols:
            out.append(
                {"label": cls.label, "read": "n/a", "detail": "this rule only looks at its own set"}
            )
            continue
        strategy = cls()
        days = series_map[symbol].dates
        previous = 0.0
        current = 0.0
        for day in days:
            targets = strategy.targets(UniverseView(series_map, symbols, day)) or {}
            previous = current
            current = float(targets.get(symbol, 0.0) or 0.0)
        if current > 0.0 and previous <= 0.0:
            read = "BUY"
        elif current > 0.0 and previous > 0.0:
            read = "HOLD"
        elif current <= 0.0 and previous > 0.0:
            read = "SELL"
        else:
            read = "FLAT"
        detail = "wants a full position" if current >= 0.999 else (
            "wants %.0f%% of a full position" % (current * 100.0) if current > 0 else "wants no position"
        )
        out.append({"label": cls.label, "read": read, "detail": detail})
    return out


def load_ticker(symbol, cfg, extra_symbols=None, verbose=False):
    symbol = symbol.upper()
    wanted = {symbol} | set(cfg["symbols"]) | set(cfg.get("sectors", [])) | set(extra_symbols or [])
    start_year = cfg.get("data", {}).get("start_year", 1998)
    bars_map = {}
    for name in wanted:
        bars_map[name] = data_mod.load_bars(name, start_year, verbose=verbose)
    return library.build_series(bars_map)


def report_text(symbol, cfg, verbose=False):
    series_map = load_ticker(symbol, cfg, verbose=verbose)
    info = indicators(symbol, cfg, series_map)
    if info is None:
        return "No data for %s." % symbol
    lines = []
    lines.append("%s   last bar %s   close %.2f   (%s today)" % (
        symbol, info["date"], info["close"],
        ("%.2f%%" % info["change_1d"]) if info["change_1d"] is not None else "no change data"))
    lines.append("")
    lines.append("Trend direction:   %s" % info["trend"])
    lines.append("Distance from 20-day average:   %s" % _fmt_pct(info["dist20"]))
    lines.append("Distance from 50-day average:   %s" % _fmt_pct(info["dist50"]))
    lines.append("Distance from 200-day average:  %s" % _fmt_pct(info["dist200"]))
    lines.append("RSI(14):            %s   (%s)" % (
        ("%.1f" % info["rsi14"]) if info["rsi14"] is not None else "n/a", info["rsi_label"]))
    lines.append("ATR(14):            %s   (%s of price)" % (
        ("%.2f" % info["atr14"]) if info["atr14"] is not None else "n/a", _fmt_pct(info["atr_pct"])))
    lines.append("Volatility:         20-day %s a year, 60-day %s a year" % (
        _fmt_pct(info["vol20"]), _fmt_pct(info["vol60"])))
    lines.append("Return:             3 months %s, 6 months %s, 12 months %s" % (
        _fmt_pct(info["ret63"]), _fmt_pct(info["ret126"]), _fmt_pct(info["ret252"])))
    lines.append("")
    lines.append("Strategy reads for %s (after today's close):" % symbol)
    for item in strategy_reads(symbol, cfg, series_map):
        lines.append("  %-36s %-5s  %s" % (item["label"], item["read"], item["detail"]))
    lines.append("")
    lines.append("These are rule states, not advice. None of these rules sees tomorrow.")
    return "\n".join(lines)


def _fmt_pct(value):
    if value is None:
        return "n/a"
    return "%+.1f%%" % value
