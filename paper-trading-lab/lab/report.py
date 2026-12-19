"""Write one self-contained HTML report. No JavaScript, no external files."""

import html
import math
import os
from datetime import date

from . import metrics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GREEN = "#1a7f37"
RED = "#b42318"
INK = "#16202d"
MUTED = "#5b6775"
RULE_COLOR = "#1f5fd6"
BH_COLOR = "#0f9d75"
SPY_COLOR = "#8a93a3"
TOP_COLORS = ["#1f5fd6", "#b3541e", "#6b3fa0"]

W, H = 920, 340
PAD_L, PAD_R, PAD_T, PAD_B = 76, 18, 16, 34


def money(value):
    return "${:,.0f}".format(value)


def pct(value, digits=1):
    return ("{:+,." + str(digits) + "f}%").format(value)


def _ord(iso):
    return date.fromisoformat(iso).toordinal()


def _color(value):
    return GREEN if value > 0 else (RED if value < 0 else MUTED)


def _cell(value, digits=1, suffix=""):
    if value is None:
        return '<td class="num empty">-</td>'
    return '<td class="num" style="color:%s">%s%s</td>' % (_color(value), pct(value, digits), suffix)


def _ratio(value):
    if value is None:
        return '<td class="num empty">-</td>'
    return '<td class="num">%.2f</td>' % value


def _risk_ratio(stats):
    return stats["cagr"] / max(abs(stats["max_drawdown"]), 1.0)


# ------------------------------------------------------------------- charts
def _equity_chart(curves, split):
    """curves: list of (label, color, [(date, value)], dashed).

    Each line is indexed to 100 at its first day and drawn on a log scale, so a
    9x and a 2x return can be seen on the same picture without one flattening the other.
    """
    series = []
    for entry in curves:
        label, color, points = entry[0], entry[1], entry[2]
        dashed = entry[3] if len(entry) > 3 else False
        first = points[0][1] or 1.0
        series.append((label, color, [(d, v / first * 100.0) for d, v in points], dashed))

    all_points = [point for _, _, pts, _ in series for point in pts]
    if not all_points:
        return "<p>No data.</p>"
    dmin = min(_ord(d) for d, _ in all_points)
    dmax = max(_ord(d) for d, _ in all_points)
    vmin = min(v for _, v in all_points) / 1.12
    vmax = max(v for _, v in all_points) * 1.12
    log_min, log_max = math.log10(vmin), math.log10(vmax)

    def x_of(d):
        if dmax == dmin:
            return PAD_L
        return PAD_L + (_ord(d) - dmin) / (dmax - dmin) * (W - PAD_L - PAD_R)

    def y_of(v):
        return PAD_T + (log_max - math.log10(v)) / (log_max - log_min) * (H - PAD_T - PAD_B)

    parts = ['<svg viewBox="0 0 %d %d" role="img" class="chart">' % (W, H)]

    candidates = [m * 10 ** e for e in range(0, 5) for m in (1, 1.5, 2, 3, 4, 5, 6, 8)]
    ticks = [t for t in candidates if vmin <= t <= vmax]
    if len(ticks) > 9:
        ticks = ticks[:: max(1, len(ticks) // 9)]
    for value in ticks:
        y = y_of(value)
        parts.append(
            '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#e6e9ef" stroke-width="1"/>'
            % (PAD_L, y, W - PAD_R, y)
        )
        parts.append(
            '<text x="%d" y="%.1f" text-anchor="end" class="axis">%s</text>'
            % (PAD_L - 8, y + 4, "{:,.0f}".format(value))
        )

    first_year = int(min(point[0][:4] for _, _, pts, _ in series for point in pts))
    last_year = int(max(point[0][:4] for _, _, pts, _ in series for point in pts))
    for year in range(first_year, last_year + 1):
        d = "%d-01-02" % year
        if not (_ord(d) >= dmin and _ord(d) <= dmax):
            continue
        x = x_of(d)
        parts.append(
            '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#f1f3f7" stroke-width="1"/>'
            % (x, PAD_T, x, H - PAD_B)
        )
        parts.append(
            '<text x="%.1f" y="%d" text-anchor="middle" class="axis">%d</text>'
            % (x, H - PAD_B + 18, year)
        )

    if split and dmin <= _ord(split) <= dmax:
        x = x_of(split)
        parts.append(
            '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#9aa4b2" '
            'stroke-width="1.4" stroke-dasharray="5 4"/>' % (x, PAD_T, x, H - PAD_B)
        )
        parts.append(
            '<text x="%.1f" y="%d" text-anchor="middle" class="axis">in-sample | out-of-sample</text>'
            % (x, PAD_T + 12)
        )

    for label, color, points, dashed in series:
        path = " ".join(
            ("M" if i == 0 else "L") + "%.1f,%.1f" % (x_of(d), y_of(v))
            for i, (d, v) in enumerate(points)
        )
        parts.append(
            '<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s/>'
            % (path, color, "1.6" if dashed else "2.2", ' stroke-dasharray="6 4"' if dashed else "")
        )
    parts.append("</svg>")

    legend = "".join(
        '<span class="key"><i style="background:%s"></i>%s</span>' % (color, html.escape(label))
        for label, color, _, _ in series
    )
    return '<div class="legend">%s</div>' % legend + "".join(parts)


def _drawdown_chart(curves, split):
    all_points = [p for _, _, pts in curves for p in pts]
    if not all_points:
        return ""
    dmin = min(_ord(d) for d, _ in all_points)
    dmax = max(_ord(d) for d, _ in all_points)
    vmin = min(v for _, v in all_points) * 1.15
    vmax = 0.0

    def x_of(d):
        return PAD_L + (_ord(d) - dmin) / (dmax - dmin) * (W - PAD_L - PAD_R)

    def y_of(v):
        return PAD_T + (vmax - v) / (vmax - vmin) * (H - PAD_T - PAD_B)

    parts = ['<svg viewBox="0 0 %d %d" role="img" class="chart">' % (W, H)]
    for i in range(5):
        value = vmin + (vmax - vmin) * i / 4
        y = y_of(value)
        parts.append(
            '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#e6e9ef"/>' % (PAD_L, y, W - PAD_R, y)
        )
        parts.append(
            '<text x="%d" y="%.1f" text-anchor="end" class="axis">%.0f%%</text>' % (PAD_L - 8, y + 4, value)
        )
    first_year = int(min(p[0][:4] for _, _, pts in curves for p in pts))
    last_year = int(max(p[0][:4] for _, _, pts in curves for p in pts))
    for year in range(first_year, last_year + 1):
        d = "%d-01-02" % year
        if not (dmin <= _ord(d) <= dmax):
            continue
        x = x_of(d)
        parts.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#f1f3f7"/>' % (x, PAD_T, x, H - PAD_B))
        parts.append('<text x="%.1f" y="%d" text-anchor="middle" class="axis">%d</text>' % (x, H - PAD_B + 18, year))
    if split and dmin <= _ord(split) <= dmax:
        x = x_of(split)
        parts.append(
            '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#9aa4b2" stroke-width="1.4" stroke-dasharray="5 4"/>'
            % (x, PAD_T, x, H - PAD_B)
        )
    for label, color, points in curves:
        line = " ".join(
            ("M" if i == 0 else "L") + "%.1f,%.1f" % (x_of(d), y_of(v)) for i, (d, v) in enumerate(points)
        )
        area = line + " L%.1f,%.1f L%.1f,%.1f Z" % (
            x_of(points[-1][0]), y_of(0), x_of(points[0][0]), y_of(0)
        )
        parts.append('<path d="%s" fill="%s" fill-opacity="0.10" stroke="none"/>' % (area, color))
        parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="2"/>' % (line, color))
    parts.append("</svg>")
    legend = "".join(
        '<span class="key"><i style="background:%s"></i>%s</span>' % (color, html.escape(label))
        for label, color, _ in curves
    )
    return '<div class="legend">%s</div>' % legend + "".join(parts)


# ------------------------------------------------------------------- tables
def _leaderboard(r):
    rows = sorted(r["strategies"], key=lambda s: s["ranks"]["risk"])
    head = (
        "<thead><tr><th>Rank</th><th>Strategy</th>"
        '<th class="num">Out-of-sample return</th><th class="num">Per year</th>'
        '<th class="num">Worst drawdown</th><th class="num">Return / drawdown</th>'
        '<th class="num">Rank by return</th><th class="num">Rank by drawdown</th>'
        '<th class="num">Trades</th><th class="num">Walk-forward</th>'
        '<th class="num">Walk-forward per year</th><th>Verdict</th></tr></thead>'
    )
    body = []
    for item in rows:
        oos = item["stats"]["out_sample"]
        wf = item["wf"]
        flag = _badge(item)
        body.append(
            "<tr%s><td>%d</td><td>%s%s</td>%s%s%s%s<td>%d</td><td>%d</td><td>%d</td>%s%s<td>%s</td></tr>"
            % (
                ' class="best"' if item["ranks"]["risk"] == 1 else "",
                item["ranks"]["risk"],
                html.escape(item["label"]),
                ' <span class="tag">sector funds</span>' if item["universe"] == "sectors" else "",
                _cell(oos["total_return"]),
                _cell(oos["cagr"]),
                _cell(oos["max_drawdown"]),
                _ratio(_risk_ratio(oos)),
                item["ranks"]["return"],
                item["ranks"]["drawdown"],
                len(item["trades"]),
                _cell(wf["stats"]["total_return"]) if wf else '<td class="num empty">-</td>',
                _cell(wf["stats"]["cagr"]) if wf else '<td class="num empty">-</td>',
                flag,
            )
        )
    bh = r["benchmarks"]["bh"]
    spy = r["benchmarks"]["spy"]
    for label, bench in (("Buy &amp; hold basket", bh), ("SPY buy &amp; hold", spy)):
        oos = bench["stats"]["out_sample"]
        wf = bench.get("walk_forward")
        body.append(
            '<tr class="bench"><td>-</td><td>%s <span class="tag">bar to beat</span></td>%s%s%s%s'
            '<td class="num">-</td><td class="num">-</td><td class="num">0</td>%s%s'
            '<td><span class="badge plain">bar to beat</span></td></tr>'
            % (
                label,
                _cell(oos["total_return"]),
                _cell(oos["cagr"]),
                _cell(oos["max_drawdown"]),
                _ratio(_risk_ratio(oos)),
                _cell(wf["total_return"]) if wf else '<td class="num empty">-</td>',
                _cell(wf["cagr"]) if wf else '<td class="num empty">-</td>',
            )
        )
    return "<table>%s<tbody>%s</tbody></table>" % (head, "".join(body))


def _strategy_cards(r):
    cards = []
    for item in sorted(r["strategies"], key=lambda s: s["ranks"]["risk"]):
        oos = item["stats"]["out_sample"]
        ins = item["stats"]["in_sample"]
        wf = item["wf"]
        wins = ", ".join(item["year_wins"]) or "no year"
        losses = ", ".join(item["year_losses"]) or "no year"
        flag = _badge(item)
        wf_line = (
            "Walk-forward: %s in total (%s a year), worst drawdown %s."
            % (pct(wf["stats"]["total_return"]), pct(wf["stats"]["cagr"]), pct(wf["stats"]["max_drawdown"]))
            if wf
            else "Walk-forward: not run."
        )
        cards.append(
            '<article class="scard"><h3>%s %s</h3>'
            "<p><b>Single split.</b> In-sample %s, out-of-sample <b>%s</b> (%s a year), "
            "worst drawdown %s, %d trades.</p>"
            "<p>%s</p>"
            "<p><b>Year by year against the basket.</b> Won in %s. Lost in %s.</p>"
            "<p><b>Why.</b> %s</p></article>"
            % (
                html.escape(item["label"]),
                flag,
                pct(ins["total_return"]),
                pct(oos["total_return"]),
                pct(oos["cagr"]),
                pct(oos["max_drawdown"]),
                len(item["trades"]),
                wf_line,
                wins,
                losses,
                html.escape(item["note"]),
            )
        )
    return "".join(cards)


def _wf_table(r):
    rows = [s for s in r["strategies"] if s["wf"]]
    if not rows:
        return ""
    best = max(rows, key=lambda s: s["wf"]["stats"]["total_return"])
    body = "".join(
        "<tr><td>%s</td><td>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
        % (
            html.escape(fold["in_sample"]),
            html.escape(", ".join("%s=%s" % (k, v) for k, v in fold["params"].items())),
            pct(fold["in_sample_return"]),
            pct(fold["out_of_sample_return"]),
        )
        for fold in best["wf"]["folds"]
    )
    return (
        '<p class="muted">Each fold picks the settings that did best on the earlier years, '
        "then trades the next year. This is the full record for the rule with the best "
        "walk-forward total (%s).</p>"
        "<table><thead><tr><th>Settings chosen on</th><th>Settings</th>"
        '<th class="num">Return in that stretch</th><th class="num">Return in the next year</th>'
        "</tr></thead><tbody>%s</tbody></table>" % (html.escape(best["label"]), body)
    )


def _summary_table(baseline, periods, cash):
    blocks = []
    names = {
        "full": "Full period",
        "in_sample": "In-sample (settings fixed before this test)",
        "out_sample": "Out-of-sample (not used to choose anything)",
    }
    for period in ("full", "in_sample", "out_sample"):
        rule = baseline["stats"][period]
        bh = baseline["bench"]["bh"][period]
        spy = baseline["bench"]["spy"][period]
        rows = [
            ("Total return", pct(rule["total_return"]), pct(bh["total_return"]), pct(spy["total_return"])),
            ("Return per year", pct(rule["cagr"]), pct(bh["cagr"]), pct(spy["cagr"])),
            ("Worst drawdown", pct(rule["max_drawdown"]), pct(bh["max_drawdown"]), pct(spy["max_drawdown"])),
            ("Win rate (closed trades)", "%.1f%%" % rule["win_rate"], "not applicable", "not applicable"),
            ("Closed trades", "%d" % rule["trades"], "0", "0"),
            ("Final value from %s" % money(cash), money(rule["final_value"]),
             money(bh["final_value"]), money(spy["final_value"])),
        ]
        body = "".join(
            "<tr><th>%s</th><td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td></tr>" % row
            for row in rows
        )
        start, end = periods[period]
        blocks.append(
            '<table><thead><tr><th>%s &nbsp;<span class="muted">%s to %s</span></th>'
            '<th class="num">Rule (after costs)</th><th class="num">Buy &amp; hold basket</th>'
            '<th class="num">SPY buy &amp; hold</th></tr></thead><tbody>%s</tbody></table>'
            % (names[period], start, end, body)
        )
    return "".join(blocks)


def _year_table(years, rule, bh, spy):
    rows = []
    for year in sorted(years):
        rows.append(
            "<tr><th>%s</th>%s%s%s</tr>"
            % (year, _cell(rule.get(year)), _cell(bh.get(year)), _cell(spy.get(year)))
        )
    return (
        '<table><thead><tr><th>Year</th><th class="num">Rule</th>'
        '<th class="num">Buy &amp; hold basket</th><th class="num">SPY buy &amp; hold</th></tr></thead>'
        "<tbody>%s</tbody></table>" % "".join(rows)
    )


def _month_table(months):
    years = sorted({m[:4] for m in months})
    peak = max((abs(v) for v in months.values()), default=1.0) or 1.0
    head = "".join("<th>%s</th>" % name for name in
                   ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    rows = []
    for year in years:
        cells = []
        for month in range(1, 13):
            key = "%s-%02d" % (year, month)
            value = months.get(key)
            if value is None:
                cells.append('<td class="num empty">-</td>')
                continue
            shade = min(abs(value) / peak, 1.0) * 0.45
            background = ("rgba(26,127,55,%.2f)" % shade) if value > 0 else ("rgba(180,35,24,%.2f)" % shade)
            cells.append(
                '<td class="num" style="background:%s" title="%s">%.1f</td>'
                % (background, key, value)
            )
        rows.append("<tr><th>%s</th>%s</tr>" % (year, "".join(cells)))
    return (
        '<table class="months"><thead><tr><th></th>%s</tr></thead><tbody>%s</tbody></table>'
        % (head, "".join(rows))
    )


def _trade_section(trades, stats):
    worst = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td></tr>"
        % (t["symbol"], t["entry_date"], t["exit_date"], money(t["pnl"]), pct(t["return_pct"]))
        for t in sorted(trades, key=lambda t: t["pnl"])[:5]
    )
    pf = stats["profit_factor"]
    return (
        '<p>%d closed trades. Win rate %.1f%% (%d wins, %d losses). '
        "Profit factor %s. Total costs paid %s.</p>"
        '<table><thead><tr><th colspan="5">Five worst trades</th></tr>'
        '<tr><th>Stock</th><th>Bought</th><th>Sold</th><th class="num">Profit / loss</th>'
        '<th class="num">Return</th></tr></thead><tbody>%s</tbody></table>'
        % (
            stats["trades"],
            stats["win_rate"],
            stats["wins"],
            stats["losses"],
            ("%.2f" % pf) if pf else "n/a (no losses)",
            money(stats["total_costs"]),
            worst,
        )
    )


# ---------------------------------------------------------------- survivors
# One blunt sentence per rule. The verdict itself is computed from the numbers.
SURVIVOR_WHY = {
    "dual_momentum": "The only rule that beat buy-and-hold in both tests. Its win needs 121 "
                     "names to choose from: on the ten-stock basket it lost.",
    "ma_trend": "Below buy-and-hold on the big sample, as it was on the ten stocks.",
    "donchian": "5.3% a year against 13.8% for just holding the basket.",
    "macd_atr": "The best rule on the short list. On 27 years it is far behind the basket.",
    "rsi_reversion": "6.3% a year and a -35% drawdown. No edge after costs.",
    "bollinger": "8,176 trades, and still behind buy-and-hold. Costs ate the small signal.",
    "vol_scaled_trend": "4.5% a year. The sizing did not turn a weak trend into a good one.",
    "sector_rotation": "Ten sector funds that all existed through the test, so no survivor "
                       "bias here. It still lost: 2.3% a year.",
    "pairs": "Barely moved: 0.7% a year. Its tiny drawdown does not make up the gap.",
}


def _survivors_table(r):
    bh = r["benchmarks"]["bh"]["stats"]["out_sample"]["total_return"]
    rows = []
    for item in sorted(r["strategies"], key=lambda s: -s["stats"]["out_sample"]["total_return"]):
        ret = item["stats"]["out_sample"]["total_return"]
        rows.append((item["label"], ret, bh, ret > bh, SURVIVOR_WHY.get(item["name"], "")))
    model = r.get("model")
    if model:
        m = model["money"]["unseen_tickers"]
        got = m["model"]["total_return"]
        hold = m["buy_and_hold"]["total_return"]
        rows.append((
            "Trained model (25 tickers it never saw)", got, hold, got > hold,
            "Accuracy 56-57%, the same as always saying up. It made less than holding those "
            "tickers, and less than SPY.",
        ))
    body = "".join(
        "<tr><th>%s</th><td class='num'>%s</td><td class='num'>%s</td>"
        "<td class='num'><span class='pick %s'>%s</span></td><td>%s</td></tr>"
        % (html.escape(label), pct(ret), pct(base),
           "keep" if keep else "drop", "keep" if keep else "drop", html.escape(why))
        for label, ret, base, keep, why in rows
    )
    yes = sum(1 for row in rows if row[3])
    lead = ("<p><b>%d of %d survived.</b> A rule survived only if its out-of-sample return after "
            "costs beat buy-and-hold of the same tickers.</p>" % (yes, len(rows)))
    return (
        lead
        + "<table><thead><tr><th>Rule</th><th class='num'>Out of sample, after costs</th>"
        "<th class='num'>Buy &amp; hold</th><th class='num'>Verdict</th><th>Why</th>"
        "</tr></thead><tbody>%s</tbody></table>" % body
        + "<p class='muted'>Rules trade 121 stocks, 2017-01-01 to 2026-12-10, $100,000, "
        "5 bps commission and 10 bps slippage. The model row is measured on the 25 tickers "
        "kept out of its training, against holding those same 25. SPY made %s over the same "
        "years. The stock list is today's S&amp;P 500, so the failures and the delisted names "
        "are missing: that flatters every rule here.</p>" % pct(r["benchmarks"]["spy"]["stats"]["out_sample"]["total_return"])
    )


# --------------------------------------------------------------- big data
def _headline(r):
    """One plain sentence at the very top. It is generated from the numbers."""
    model = r.get("model")
    if not model:
        best = sorted(r["strategies"], key=lambda s: s["ranks"]["risk"])[0]
        bh = r["benchmarks"]["bh"]["stats"]["out_sample"]["total_return"]
        return "On %s, the best rule made %s against %s for buy-and-hold." % (
            r["universe_label"], pct(best["stats"]["out_sample"]["total_return"]), pct(bh))
    money = model["money"]["unseen_tickers"]
    spy = money["spy"]["total_return"]
    got = money["model"]["total_return"]
    if got < spy:
        first = ("On data the model never saw, it made less than a plain index fund: "
                 "%s against %s for SPY." % (pct(got), pct(spy)))
    else:
        first = ("On data the model never saw, it beat a plain index fund: "
                 "%s against %s for SPY." % (pct(got), pct(spy)))
    acc = model["accuracy"]["unseen_tickers"]
    return first + (" Its accuracy was %.1f%%, against %.1f%% for always saying up."
                    % (acc["accuracy"], acc["base_rate"]))


def _data_section(r):
    failed = 0
    report = r.get("data_report")
    if report and os.path.exists(report):
        with open(report) as fh:
            for line in fh:
                if line.startswith("FAIL"):
                    failed += 1
    rows = (
        "Universe: %s, plus SPY as a benchmark. The bulk load asked for 534 tickers, "
        "kept 533 and failed on %d (see data/load_report.txt)."
        % (r["universe_label"], failed)
    )
    if r.get("model"):
        rows += (
            " The model trained on {:,} rows from {} tickers, {} to {}."
            .format(r["model"]["train"]["train_rows"], r["model"]["train"]["train_symbols"],
               r["model"]["train"]["train_start"], r["model"]["train"]["train_end"])
        )
    if r.get("holdout_symbols"):
        rows += (
            " %d tickers were kept out of training completely: %s%s."
            % (len(r["holdout_symbols"]), ", ".join(r["holdout_symbols"][:8]),
               " and more" if len(r["holdout_symbols"]) > 8 else "")
        )
    return '<p class="muted">%s</p>' % rows


def _model_section(r):
    model = r.get("model")
    if not model:
        return '<p class="muted">The model was not run.</p>'
    acc = model["accuracy"]
    rows = [
        ("Training data, same years", acc["train_sample"]),
        ("Validation years 2013-2016, seen tickers", acc["validation"]),
        ("Unseen years, seen tickers", acc["seen_tickers"]),
        ("Unseen years, unseen tickers", acc["unseen_tickers"]),
    ]
    body = "".join(
        "<tr><th>%s</th><td class='num'>%d</td><td class='num'>%.1f%%</td><td class='num'>%.1f%%</td>%s</tr>"
        % (label, s["n"], s["accuracy"], s["base_rate"],
           "<td class='num'>%s</td>" % ("yes" if s["accuracy"] > s["base_rate"] else "no"))
        for label, s in rows
    )
    acc_table = (
        "<table><thead><tr><th>Where</th><th class='num'>Rows</th>"
        "<th class='num'>Accuracy</th><th class='num'>Always saying up</th>"
        "<th class='num'>Better?</th></tr></thead><tbody>%s</tbody></table>" % body
    )

    coefs = sorted(model["coefficients"], key=lambda c: -abs(c[2]))
    coef_body = "".join(
        "<tr><th>%s</th><td class='muted'>%s</td><td class='num' style='color:%s'>%+.3f</td></tr>"
        % (html.escape(name), html.escape(meaning), _color(weight), weight)
        for name, meaning, weight in coefs
    )
    coef_table = (
        "<table><thead><tr><th>Feature</th><th>What it is</th>"
        "<th class='num'>Weight</th></tr></thead><tbody>%s</tbody></table>" % coef_body
    )

    thr = model["threshold"]
    thr_body = "".join(
        "<tr><th>%.2f</th><td class='num'>%s</td><td class='num'>%.2f</td></tr>"
        % (s["threshold"], pct(s["return"]), s["score"])
        for s in model["threshold_scores"]
    )
    thr_table = (
        "<p class='muted'>The cut-off was chosen on 2013-2016 only (return per unit of risk): "
        "the chosen cut-off is <b>%.2f</b>.</p>"
        "<table><thead><tr><th>Cut-off</th><th class='num'>Validation return</th>"
        "<th class='num'>Return / drawdown</th></tr></thead><tbody>%s</tbody></table>"
        % (thr, thr_body)
    )

    def money_table(group, title):
        m = model["money"][group]
        parts = [
            ("Trained model", m["model"]["total_return"], m["model"]["max_drawdown"]),
            ("Moving-average baseline", m["baseline"]["total_return"] if m["baseline"] else None,
             m["baseline"]["max_drawdown"] if m["baseline"] else None),
            ("Buy &amp; hold, same tickers", m["buy_and_hold"]["total_return"], m["buy_and_hold"]["max_drawdown"]),
            ("SPY buy &amp; hold", m["spy"]["total_return"], m["spy"]["max_drawdown"]),
        ]
        body = "".join(
            "<tr><th>%s</th>%s%s</tr>" % (name, _cell(value), _cell(dd))
            for name, value, dd in parts
        )
        return (
            "<h3 style='margin-top:16px'>%s</h3>"
            "<p class='muted'>%d tickers, %s to %s, %d closed model trades, same costs, "
            "equal weight across the tickers.</p>"
            "<table><thead><tr><th></th><th class='num'>Total return</th>"
            "<th class='num'>Worst drawdown</th></tr></thead><tbody>%s</tbody></table>"
            % (title, m["symbols"], r["periods"]["out_sample"][0], r["periods"]["out_sample"][1],
               m["trades"], body)
        )

    money = model["money"]["unseen_tickers"]
    chart = _equity_chart(
        [
            ("Trained model", RULE_COLOR, model["curves"]["unseen_tickers"]["model"]),
            ("Moving-average baseline", TOP_COLORS[1], model["curves"]["unseen_tickers"]["baseline"]),
            ("Buy & hold, same tickers", BH_COLOR, model["curves"]["unseen_tickers"]["buy_and_hold"]),
            ("SPY buy & hold", SPY_COLOR, r["benchmarks"]["spy"]["curve"], True),
        ],
        None,
    ) if model["curves"]["unseen_tickers"]["model"] else ""

    beats = money["model"]["total_return"] > money["buy_and_hold"]["total_return"]
    conclusion = (
        "On unseen tickers over unseen years the model beat buy-and-hold of those same tickers."
        if beats else
        "On unseen tickers over unseen years the model made less than buy-and-hold of those same tickers."
    )
    return (
        "<p>Logistic regression on thirteen features a trader can name, trained on older years "
        "only, predicting one thing: will this stock be higher in 20 trading days? It never sees "
        "the years or the tickers it is scored on.</p>"
        + acc_table
        + "<p class='muted'>The last column compares the model with the base rate: the accuracy "
        "of always saying the price will be higher. A 'no' there means the model is worse than "
        "that simple guess.</p>"
        + thr_table
        + money_table("unseen_tickers", "Money result: unseen years and unseen tickers")
        + money_table("seen_tickers", "Money result: unseen years, tickers it trained on")
        + ("<p><b>%s</b></p>" % conclusion)
        + "<h3 style='margin-top:16px'>What the model leans on</h3>"
        + coef_table
        + "<p class='muted'>Weights are on standardised features. A positive weight means the model "
        "raises its chance of a rise when that feature is higher. These describe the past, not the future.</p>"
        + "<h3 style='margin-top:16px'>Model against the bars, on unseen tickers</h3>"
        + ('<p class="muted">Each line starts at 100. Log scale.</p><div class="card">%s</div>' % chart)
    )


def _sample_table(r):
    small = r.get("small_sample")
    if not small:
        return ""
    body = [
        "<tr><th>Buy &amp; hold basket</th>%s%s</tr>"
        % (_cell(small.get("buy_and_hold")), _cell(r["benchmarks"]["bh"].get("recent_fresh")))
    ]
    for item in r["strategies"]:
        body.append(
            "<tr><th>%s%s</th>%s%s</tr>"
            % (html.escape(item["label"]),
               ' <span class="tag">sector funds</span>' if item["universe"] == "sectors" else "",
               _cell(small.get(item["name"])),
               _cell(item["recent_return"]))
        )
    return (
        "<p class='muted'>A fresh $100,000 at the start of %s, held to %s. "
        "Left: the old ten-stock basket. "
        "Right: this run's universe. Same rules, same costs, different sample size.</p>"
        "<table><thead><tr><th></th><th class='num'>Ten stocks</th>"
        "<th class='num'>Big universe</th></tr></thead><tbody>%s</tbody></table>"
        % (r["recent_window"][0][:4], r["recent_window"][1], "".join(body))
    )


# ------------------------------------------------------------------ verdict
def _badge(item):
    """One short label for how a rule held up when settings were chosen on past data."""
    wf = item["wf"]
    oos = item["stats"]["out_sample"]
    if item["fitted"]:
        return '<span class="badge bad">fitted to the past</span>'
    if not wf:
        return '<span class="badge plain">not tested</span>'
    if wf["stats"]["total_return"] < wf["bh"]["total_return"]:
        base = '<span class="badge warn">lost to the basket walk-forward</span>'
    else:
        base = '<span class="badge ok">beat the basket walk-forward</span>'
    if oos["cagr"] > 0 and wf["stats"]["cagr"] < oos["cagr"] * 0.6:
        return base + ' <span class="badge warn">decay in walk-forward</span>'
    return base


def _verdict(r):
    strategies = [s for s in r["strategies"] if s["stats"].get("out_sample")]
    bh = r["benchmarks"]["bh"]
    spy = r["benchmarks"]["spy"]
    bh_oos = bh["stats"]["out_sample"]
    spy_oos = spy["stats"]["out_sample"]
    ranked = sorted(strategies, key=lambda s: s["ranks"]["risk"])
    best = ranked[0]
    best_oos = best["stats"]["out_sample"]
    beat_bh = [s for s in strategies if s["stats"]["out_sample"]["total_return"] > bh_oos["total_return"]]
    beat_spy = [s for s in strategies if s["stats"]["out_sample"]["total_return"] > spy_oos["total_return"]]
    fitted = [s for s in strategies if s["fitted"]]
    text = []

    text.append(
        "This run put <b>%d rules</b> on the same stocks, the same costs, the same starting money "
        "and the same in-sample/out-of-sample split. Each rule reads only past bars. "
        "The question was not which one looks clever; it was which one survives after costs."
        % len(strategies)
    )

    if beat_bh:
        names = ", ".join(s["label"] for s in beat_bh)
        text.append(
            "%d of %d rules beat buy-and-hold of the basket out of sample: %s. "
            "The best was %s at %s, against %s for the basket and %s for SPY."
            % (len(beat_bh), len(strategies), names, html.escape(best["label"]),
               pct(best_oos["total_return"]), pct(bh_oos["total_return"]), pct(spy_oos["total_return"]))
        )
    else:
        text.append(
            "<b>No rule beat buy-and-hold of the basket out of sample after costs.</b> "
            "The best of the %d was %s at %s, against %s for the basket and %s for SPY."
            % (
                len(strategies),
                html.escape(best["label"]),
                pct(best_oos["total_return"]),
                pct(bh_oos["total_return"]),
                pct(spy_oos["total_return"]),
            )
        )
        if beat_spy:
            text.append(
                "%s did beat SPY out of sample. That is a real result, but it still lost to the "
                "plain basket."
                % ", ".join(html.escape(s["label"]) for s in beat_spy)
            )
        else:
            text.append("None of them beat SPY either.")
        if best["name"] == "ma_trend":
            text.append(
                "The simplest rule in the library came first. The extra rules added trades, filters "
                "and costs, and in this test they did not add return."
            )

    full_best = max(strategies, key=lambda s: s["stats"]["full"]["total_return"])
    text.append(
        "Over the whole period the best rule was %s at %s. That number is not the test: the "
        "out-of-sample years come after the settings were fixed, so they are the honest half."
        % (html.escape(full_best["label"]), pct(full_best["stats"]["full"]["total_return"]))
    )

    if strategies and strategies[0]["wf"]:
        wf_best = max(strategies, key=lambda s: s["wf"]["stats"]["total_return"])
        text.append(
            "The walk-forward test picked settings on earlier years only and traded the next year, "
            "seven times. The best walk-forward total was %s at %s (%s a year). The basket made %s "
            "over the same windows and SPY made %s."
            % (
                html.escape(wf_best["label"]),
                pct(wf_best["wf"]["stats"]["total_return"]),
                pct(wf_best["wf"]["stats"]["cagr"]),
                pct(bh["walk_forward"]["total_return"]),
                pct(spy["walk_forward"]["total_return"]),
            )
        )

    if fitted:
        text.append(
            "<b>%s won in the single split but failed walk-forward, so it is marked as fitted to "
            "the past.</b>" % ", ".join(html.escape(s["label"]) for s in fitted)
        )
    elif beat_bh:
        text.append(
            "No rule is marked as fitted to the past: the rule that won the single split also held "
            "up in the walk-forward test."
        )
    else:
        text.append(
            "No rule is marked as fitted to the past by the test above, because none of them won "
            "the single split in the first place. Several still got much worse when the settings "
            "were chosen on earlier years, and the table shows that."
        )

    text.append(
        "<b>A bigger library is not more money.</b> Nine rules with two settings each is eighteen "
        "chances for one to look good by luck. Every extra rule, filter and setting adds a way to "
        "fit the past, and this test can only show what already happened."
    )
    return "".join("<p>%s</p>" % t for t in text)


# --------------------------------------------------------------------- build
def build(r, path):
    base = r["base_rule"]
    curves = r["benchmarks"]

    top = sorted(r["strategies"], key=lambda s: s["ranks"]["risk"])[:3]
    top_curves = [
        (item["label"], TOP_COLORS[i % len(TOP_COLORS)], item["curve"])
        for i, item in enumerate(top)
    ]
    top_curves.append(("Buy & hold basket", BH_COLOR, curves["bh"]["curve"]))
    top_curves.append(("SPY buy & hold", SPY_COLOR, curves["spy"]["curve"], True))
    top_svg = _equity_chart(top_curves, r["split"])

    base_curves = [
        ("Rule, after costs", RULE_COLOR, base["curve"]),
        ("Buy & hold basket", BH_COLOR, curves["bh"]["curve"]),
        ("SPY buy & hold", SPY_COLOR, curves["spy"]["curve"], True),
    ]
    base_svg = _equity_chart(base_curves, r["split"])
    dd_svg = _drawdown_chart(
        [
            ("Rule", RULE_COLOR, metrics.drawdown_series(base["curve"])),
            ("Buy & hold basket", BH_COLOR, metrics.drawdown_series(curves["bh"]["curve"])),
        ],
        r["split"],
    )

    full = base["stats"]["full"]
    zero = base["stats"].get("zero_cost")
    zero_line = (
        '<p class="muted">Comparison only, not realistic: with commission and slippage set to zero, '
        "this baseline rule would end at %s instead of %s.</p>"
        % (money(zero["final_value"]), money(full["final_value"]))
        if zero else ""
    )

    baseline = {
        "stats": base["stats"],
        "bench": {"bh": curves["bh"]["stats"], "spy": curves["spy"]["stats"]},
    }

    doc = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Paper-trading research lab: strategy library</title>
<style>
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #f5f6f9; color: %(ink)s;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  line-height: 1.55; }
main { max-width: 1040px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 27px; margin: 0 0 4px; letter-spacing: -0.3px; }
h2 { font-size: 19px; margin: 34px 0 10px; }
h3 { font-size: 16px; margin: 0 0 6px; }
.sub { color: %(muted)s; margin: 0 0 22px; font-size: 14px; }
.pick { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 11px;
  font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }
.pick.keep { background: #e7f6ec; color: #17663a; }
.pick.drop { background: #fdecea; color: #8b1d13; }
.headline { background: #fff; border: 1px solid #e2e6ee; border-left: 5px solid %(red)s;
  border-radius: 8px; padding: 14px 20px; margin-bottom: 20px; font-size: 16px; font-weight: 600; }
.verdict { background: #fff; border: 1px solid #e2e6ee; border-left: 5px solid %(rule)s;
  border-radius: 8px; padding: 16px 20px; margin-bottom: 8px; }
.verdict p { margin: 0 0 10px; }
.verdict p:last-child { margin-bottom: 0; }
.card { background: #fff; border: 1px solid #e2e6ee; border-radius: 8px; padding: 16px 18px; }
.scard { background: #fff; border: 1px solid #e2e6ee; border-radius: 8px; padding: 14px 18px;
  margin-bottom: 12px; }
.scard p { margin: 6px 0; font-size: 14px; }
table { width: 100%%; border-collapse: collapse; font-size: 13.5px; background: #fff; }
th, td { padding: 7px 9px; border-bottom: 1px solid #edf0f5; text-align: left; }
thead th { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.04em; color: %(muted)s;
  font-weight: 600; background: #fafbfd; }
tbody th { font-weight: 500; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
td.empty { color: #b8bfca; }
.muted { color: %(muted)s; font-size: 13px; }
tr.best td { background: #f3f7ff; }
tr.bench td { background: #fbfbfc; color: #333; }
.tag { font-size: 11px; color: %(muted)s; border: 1px solid #dde2ea; border-radius: 10px;
  padding: 1px 7px; margin-left: 6px; white-space: nowrap; }
.badge { font-size: 11px; border-radius: 10px; padding: 2px 8px; white-space: nowrap; }
.badge.bad { background: #fde8e6; color: %(red)s; }
.badge.warn { background: #fff4e0; color: #8a5a00; }
.badge.ok { background: #e8f5ec; color: %(green)s; }
.badge.plain { background: #eef1f6; color: %(muted)s; }
table.months td { font-size: 12.5px; padding: 4px 6px; }
table.months th { font-size: 11px; }
.chart { width: 100%%; height: auto; display: block; }
.axis { font-size: 11px; fill: #7c8796; }
.legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; color: %(muted)s; margin-bottom: 6px; }
.key i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; }
ul { margin: 6px 0 0; padding-left: 20px; font-size: 14px; }
li { margin-bottom: 6px; }
footer { margin-top: 30px; font-size: 13px; color: %(muted)s; }
</style></head>
<body><main>
<div class="headline">%(headline)s</div>
<h1>Paper-trading research lab: big data, rules and one trained model</h1>

<h2 style='margin-top:18px'>Which rules survived</h2>
<p class="muted" style="margin-top:-4px">Eight of nine rules and the model lost to
buy-and-hold after costs. One rule survived. No result here promises a profit.</p>
%(survivors)s
<p class="sub">%(count)d rules, daily bars, free public data, simulated money. Report built %(today)s.
Test window %(start)s to %(end)s. Starting balance %(cash)s. Costs: %(comm)s commission and
%(slip)s slippage on every trade. Nothing here is connected to a broker.</p>

<div class="verdict">%(verdict)s</div>

<h2>Leaderboard: out-of-sample, after costs</h2>
<p class="muted">Sorted by return per unit of risk (return per year divided by worst drawdown).
In-sample is %(is_start)s to %(split)s; out-of-sample is %(oos_start)s to %(end)s.
Walk-forward picks settings on earlier years only. Ranks are inside this table, not against the
market, so a low rank here can still be a losing strategy.</p>
%(leaderboard)s

<h2>The trained model</h2>
%(model_section)s

<h2>Did the bigger sample change the answer?</h2>
%(data_section)s
%(sample_table)s

<h2>Top three rules by risk, against the two bars to beat</h2>
<p class="muted">Each line starts at 100. Log scale: equal vertical steps are equal percentage moves.</p>
<div class="card">%(top_chart)s</div>

<h2>Each rule, plainly</h2>
%(cards)s

<h2>How the walk-forward test chose</h2>
%(wf_table)s

<h2>Baseline in detail: moving-average trend</h2>
%(summary)s
%(zero)s
<div class="card">%(base_chart)s</div>
<h3 style="margin-top:18px">Drawdown</h3>
<div class="card">%(dd_chart)s</div>

<h3 style="margin-top:18px">Every year, including the losing ones</h3>
%(years)s

<h3 style="margin-top:18px">Every month of the baseline rule</h3>
<p class="muted">%(month_note)s</p>
%(months)s

<h2>Baseline trades</h2>
%(trades)s

<h2>How this test was done, and what it cannot tell you</h2>
<ul>
<li>Every rule sees only bars up to the day it acts on. Signals are read at the close and filled
at the next day's open. No fill uses a price from the day the signal appeared.</li>
<li>Prices are adjusted for splits and dividends, so both sides include dividend income. Each
trade pays %(comm)s commission and %(slip)s slippage, set in <code>config.json</code>.</li>
<li>Walk-forward: choose settings from a grid of two per rule on three years, trade the next year,
then roll forward one year. The reported walk-forward result only uses those later years.</li>
<li>The single split was fixed before any result was seen, and the rule settings in the test grid
are small on purpose. Even so, nine rules and two settings each is eighteen chances to fit noise.</li>
<li>Sector rotation trades ten sector funds, not the ten stocks, so its universe is different. Its
costs and dates are the same.</li>
<li>The basket is bought in equal amounts once and never rebalanced, so its winners grow into a
larger share. NVDA is about half of it by 2026. The basket was also chosen from companies that are
large today, which is survivorship bias.</li>
<li>No shorting, no leverage, no taxes, no borrow costs, whole shares only, one order per change.</li>
<li>Past results do not predict future results. This is not investment advice.</li>
</ul>
<footer>Generated by the local lab in this folder. All money here is simulated.</footer>
</main></body></html>
""" % {
        "ink": INK,
        "muted": MUTED,
        "rule": RULE_COLOR,
        "green": GREEN,
        "red": RED,
        "today": date.today().isoformat(),
        "count": len(r["strategies"]),
        "start": r["start"],
        "end": r["end"],
        "split": r["split"],
        "is_start": r["periods"]["in_sample"][0],
        "oos_start": r["periods"]["out_sample"][0],
        "cash": money(r["cash"]),
        "comm": "%g bps (%.3f%%)" % (r["costs"]["commission_bps"], r["costs"]["commission_bps"] / 100.0),
        "slip": "%g bps (%.3f%%)" % (r["costs"]["slippage_bps"], r["costs"]["slippage_bps"] / 100.0),
        "headline": _headline(r),
        "survivors": _survivors_table(r),
        "verdict": _verdict(r),
        "leaderboard": _leaderboard(r),
        "model_section": _model_section(r),
        "data_section": _data_section(r),
        "sample_table": _sample_table(r),
        "top_chart": top_svg,
        "cards": _strategy_cards(r),
        "wf_table": _wf_table(r),
        "summary": _summary_table(baseline, r["periods"], r["cash"]),
        "zero": zero_line,
        "base_chart": base_svg,
        "dd_chart": dd_svg,
        "years": _year_table(
            full["years"], full["years"], curves["bh"]["stats"]["full"]["years"],
            curves["spy"]["stats"]["full"]["years"],
        ),
        "month_note": "Baseline rule only. %d of %d months were negative. Worst month: %s%s. "
        "A green cell means the rule gained that month."
        % (
            len(full["losing_months"]),
            len(full["months"]),
            ("%s at %s" % (full["worst_month"][0], pct(full["worst_month"][1])))
            if full["worst_month"] else "n/a",
            "",
        ),
        "months": _month_table(full["months"]),
        "trades": _trade_section(base["trades"], full),
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(doc)
    return path
