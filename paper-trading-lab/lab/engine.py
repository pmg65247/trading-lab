"""Portfolio simulator: target positions, costs, fills, cash and daily equity.

One engine runs every strategy, the history backtest and the paper account. A
strategy says what fraction of one position slot it wants, read at the close,
and the fill happens at the next day's open. No fill uses a price from the day
the signal appeared.
"""

import math

from .views import UniverseView


def _commission(costs, notional):
    return abs(notional) * costs["commission_bps"] / 10000.0


def _slip(costs):
    return costs["slippage_bps"] / 10000.0


class PortfolioSim:
    def __init__(self, series_map, symbols, calendar, strategy, costs, starting_cash,
                 position_size_pct=10.0, max_positions=10, target_change_threshold=0.1,
                 allowed_dates=None, on_signal=None):
        self.series_map = series_map
        self.symbols = list(symbols)
        self.calendar = [d for d in calendar if allowed_dates is None or d in allowed_dates]
        self.strategy = strategy
        self.costs = costs
        self.position_size_pct = float(position_size_pct)
        self.max_positions = int(max_positions)
        self.target_change_threshold = float(target_change_threshold)
        self.applied = {}
        self.starting_cash = float(starting_cash)
        self.cash = float(starting_cash)
        self.positions = {}
        self.closed_trades = []
        self.equity_points = []
        self.exposure_points = []
        self.pending = {}
        self.last_close = {}
        self.on_signal = on_signal

    # ---- helpers ---------------------------------------------------------
    def _equity(self):
        value = self.cash
        for symbol, pos in self.positions.items():
            value += pos["shares"] * self.last_close.get(symbol, pos["last_price"])
        return value

    def _log_signal(self, day, symbol, action, reason, price=None, **extra):
        if self.on_signal:
            self.on_signal(day, symbol, action, reason, price, extra)

    # ---- one trading day -------------------------------------------------
    def step(self, day):
        # 1. Fill yesterday's targets at today's open.
        pending, self.pending = self.pending, {}
        for symbol, target in pending.items():
            series = self.series_map.get(symbol)
            i = series.index.get(day) if series is not None else None
            if i is None:
                self._log_signal(day, symbol, "skipped", "no bar today")
                continue
            self._rebalance(day, symbol, target, i)

        # 2. Mark the book at the close.
        for symbol in self.symbols:
            series = self.series_map.get(symbol)
            if series is None:
                continue
            i = series.index.get(day)
            if i is not None:
                self.last_close[symbol] = series.close[i]
        equity = self._equity()
        self.equity_points.append((day, equity))
        invested = equity - self.cash
        self.exposure_points.append((day, (invested / equity * 100.0) if equity > 0 else 0.0))

        # 3. Ask the strategy what it wants, using data up to today's close.
        view = UniverseView(self.series_map, self.symbols, day)
        wanted = self.strategy.targets(view) or {}
        cleaned = {}
        for symbol, target in wanted.items():
            if symbol not in self.symbols:
                continue
            try:
                target = float(target)
            except (TypeError, ValueError):
                continue
            cleaned[symbol] = max(0.0, min(1.0, target))
        active = sorted(
            ((s, t) for s, t in cleaned.items() if t > 0.0), key=lambda kv: kv[1], reverse=True
        )
        keep = {s for s, _ in active[: self.max_positions]}
        self.pending = {s: (t if s in keep else 0.0) for s, t in cleaned.items()}

    # ---- orders ----------------------------------------------------------
    def _rebalance(self, day, symbol, target, i):
        """Trade only when the strategy's target changes.

        Holding a position does not cause buying and selling as its value drifts,
        because that is not what the rule asked for and it costs money.
        """
        equity_prev = self.equity_points[-1][1] if self.equity_points else self.starting_cash
        slot = equity_prev * self.position_size_pct / 100.0
        series = self.series_map[symbol]
        open_price = series.open[i]
        close_price = series.close[i]
        if open_price <= 0:
            return
        position = self.positions.get(symbol)
        last_target = self.applied.get(symbol, 0.0)
        if position is None and target <= 0.0:
            self.applied[symbol] = 0.0
            return
        if position is not None and abs(target - last_target) < self.target_change_threshold:
            return
        if position is not None and target <= 0.0:
            self._sell(day, symbol, position["shares"], i, "target flat")
            self.applied[symbol] = 0.0
            return
        current_value = position["shares"] * open_price if position else 0.0
        desired = slot * target
        difference = desired - current_value
        if difference > 0.0:
            if self._buy(day, symbol, difference, i):
                self.applied[symbol] = target
        elif position is not None:
            price = open_price * (1.0 - _slip(self.costs))
            shares = int(math.floor(-difference / price)) if price > 0 else 0
            shares = min(shares, position["shares"])
            if shares > 0:
                self._sell(day, symbol, shares, i, "target smaller")
                self.applied[symbol] = target

    def _buy(self, day, symbol, budget, i):
        position = self.positions.get(symbol)
        if position is None and len(self.positions) >= self.max_positions:
            self._log_signal(day, symbol, "skipped", "max positions already held")
            return False
        bar_open = self.series_map[symbol].open[i]
        bar_close = self.series_map[symbol].close[i]
        price = bar_open * (1.0 + _slip(self.costs))
        unit_cost = price * (1.0 + self.costs["commission_bps"] / 10000.0)
        shares = int(math.floor(budget / unit_cost))
        affordable = int(math.floor(self.cash / unit_cost))
        if shares > affordable:
            shares = affordable
        if shares <= 0:
            self._log_signal(day, symbol, "skipped", "not enough cash for one share", price)
            return False
        notional = shares * price
        fee = _commission(self.costs, notional)
        self.cash -= notional + fee
        if position is None:
            self.positions[symbol] = {
                "shares": shares,
                "entry_date": day,
                "entry_price": price,
                "entry_fee": fee,
                "last_price": bar_close,
            }
        else:
            total_shares = position["shares"] + shares
            position["entry_price"] = (
                position["entry_price"] * position["shares"] + price * shares
            ) / total_shares
            position["shares"] = total_shares
            position["entry_fee"] += fee
        self._log_signal(day, symbol, "buy", "target moved up", price, shares=shares, cash=self.cash)
        return True

    def _sell(self, day, symbol, shares, i, reason):
        position = self.positions.get(symbol)
        if position is None or shares <= 0:
            return
        shares = min(shares, position["shares"])
        price = self.series_map[symbol].open[i] * (1.0 - _slip(self.costs))
        notional = shares * price
        fee = _commission(self.costs, notional)
        self.cash += notional - fee
        fraction = shares / position["shares"]
        entry_cost = fraction * (position["shares"] * position["entry_price"] + position["entry_fee"])
        proceeds = notional - fee
        self.closed_trades.append(
            {
                "symbol": symbol,
                "entry_date": position["entry_date"],
                "entry_price": position["entry_price"],
                "exit_date": day,
                "exit_price": price,
                "shares": shares,
                "entry_cost": entry_cost,
                "proceeds": proceeds,
                "pnl": proceeds - entry_cost,
                "return_pct": (proceeds / entry_cost - 1.0) * 100.0 if entry_cost else 0.0,
                "costs": fraction * position["entry_fee"] + fee,
                "reason": reason,
            }
        )
        position["shares"] -= shares
        position["entry_fee"] -= fraction * position["entry_fee"]
        if position["shares"] <= 0:
            del self.positions[symbol]
        self._log_signal(
            day, symbol, "sell", reason, price, shares=shares,
            pnl=proceeds - entry_cost, cash=self.cash,
        )

    # ---- run -------------------------------------------------------------
    def run(self):
        for day in self.calendar:
            self.step(day)
        return self.equity_points


def buy_and_hold(series_map, symbols, calendar, costs, starting_cash):
    """Equal-weight buy and hold of a basket, same costs, paid once at entry.

    No rebalancing: each stock keeps the value it grows to. Dividends are
    already inside the adjusted prices.
    """
    if not calendar:
        return [], {}
    first_day = calendar[0]
    prices = {}
    for symbol in symbols:
        series = series_map.get(symbol)
        if series is None:
            continue
        for i, day in enumerate(series.dates):
            if day >= first_day:
                prices[symbol] = series.open[i] * (1.0 + _slip(costs))
                break
    if not prices:
        return [], {}
    per_symbol = starting_cash / len(prices)
    cash = starting_cash
    units = {}
    for symbol, price in prices.items():
        budget = min(per_symbol, cash)
        shares = int(math.floor(budget / (price * (1.0 + costs["commission_bps"] / 10000.0))))
        if shares <= 0:
            continue
        notional = shares * price
        fee = _commission(costs, notional)
        cash -= notional + fee
        units[symbol] = {"shares": shares, "entry_price": price, "entry_fee": fee}

    last = {symbol: info["entry_price"] for symbol, info in units.items()}
    curve = []
    for day in calendar:
        for symbol in units:
            series = series_map[symbol]
            i = series.index.get(day)
            if i is not None:
                last[symbol] = series.close[i]
        value = cash + sum(info["shares"] * last[symbol] for symbol, info in units.items())
        curve.append((day, value))
    return curve, units
