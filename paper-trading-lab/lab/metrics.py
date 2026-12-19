"""Numbers for the report. Plain arithmetic, no smoothing and no cherry-picking."""

from datetime import date


def _days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def total_return(series, base=None):
    if not series:
        return 0.0
    start = series[0][1] if base is None else base
    return (series[-1][1] / start - 1.0) * 100.0


def cagr(series, base=None):
    if len(series) < 2:
        return 0.0
    start = series[0][1] if base is None else base
    if start <= 0:
        return 0.0
    years = _days(series[0][0], series[-1][0]) / 365.25
    if years <= 0:
        return 0.0
    growth = series[-1][1] / start
    if growth <= 0:
        return -100.0
    return (growth ** (1.0 / years) - 1.0) * 100.0


def drawdown_series(series):
    peak = series[0][1] if series else 0.0
    out = []
    for day, value in series:
        peak = max(peak, value)
        out.append((day, (value / peak - 1.0) * 100.0 if peak else 0.0))
    return out


def max_drawdown(series):
    dd = drawdown_series(series)
    return min((v for _, v in dd), default=0.0)


def worst_month(series):
    months = monthly_returns(series)
    if not months:
        return None
    return min(months.items(), key=lambda kv: kv[1])


def yearly_returns(series, base=None):
    """Return per calendar year, measured from the previous year's last value."""
    out = {}
    if not series:
        return out
    base = series[0][1] if base is None else base
    year = series[0][0][:4]
    last = base
    for day, value in series:
        if day[:4] != year:
            out[year] = (last / base - 1.0) * 100.0
            year = day[:4]
            base = last
        last = value
    out[year] = (last / base - 1.0) * 100.0
    return out


def monthly_returns(series, base=None):
    """Return per 'YYYY-MM', measured from the previous month's last value."""
    out = {}
    if not series:
        return out
    base = series[0][1] if base is None else base
    month = series[0][0][:7]
    last = base
    for day, value in series:
        if day[:7] != month:
            out[month] = (last / base - 1.0) * 100.0
            month = day[:7]
            base = last
        last = value
    out[month] = (last / base - 1.0) * 100.0
    return out


def slice_series(series, start, end):
    return [(d, v) for d, v in series if start <= d <= end]


def trade_stats(trades):
    closed = [t for t in trades if t["exit_date"]]
    wins = [t for t in closed if t["pnl"] > 0]
    losses = [t for t in closed if t["pnl"] <= 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = -sum(t["pnl"] for t in losses)
    return {
        "trades": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": (len(wins) / len(closed) * 100.0) if closed else 0.0,
        "avg_win": (gross_win / len(wins)) if wins else 0.0,
        "avg_loss": (-gross_loss / len(losses)) if losses else 0.0,
        "profit_factor": (gross_win / gross_loss) if gross_loss > 0 else None,
        "total_costs": sum(t["costs"] for t in closed),
    }


def summarise(series, trades, label, base=None):
    stats = trade_stats(trades)
    years = yearly_returns(series, base)
    months = monthly_returns(series, base)
    losing_years = sorted(y for y, r in years.items() if r < 0)
    losing_months = sorted(m for m, r in months.items() if r < 0)
    return {
        "label": label,
        "start": series[0][0] if series else "",
        "end": series[-1][0] if series else "",
        "final_value": series[-1][1] if series else 0.0,
        "total_return": total_return(series, base),
        "cagr": cagr(series, base),
        "max_drawdown": max_drawdown(series),
        "trades": stats["trades"],
        "win_rate": stats["win_rate"],
        "wins": stats["wins"],
        "losses": stats["losses"],
        "profit_factor": stats["profit_factor"],
        "total_costs": stats["total_costs"],
        "years": years,
        "months": months,
        "losing_years": losing_years,
        "losing_months": losing_months,
        "worst_month": min(months.items(), key=lambda kv: kv[1]) if months else None,
    }
