"""Bounded views of daily bars, plus cached indicators.

A strategy receives a View. The View stops at today's bar, so a strategy cannot
read tomorrow's price. Each indicator is computed once per symbol and reused, and
reading it at index i only uses bars up to i.
"""

import bisect
import math
from array import array

TRADING_DAYS = 252


# ---------------------------------------------------------------- indicators
def sma(values, n):
    out = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def ema(values, n):
    out = [None] * len(values)
    if n <= 0:
        return out
    k = 2.0 / (n + 1.0)
    prev = None
    for i, value in enumerate(values):
        prev = value if prev is None else value * k + prev * (1.0 - k)
        if i >= n - 1:
            out[i] = prev
    return out


def rolling_max(values, n):
    out = [None] * len(values)
    window = []
    for i, value in enumerate(values):
        while window and values[window[-1]] <= value:
            window.pop()
        window.append(i)
        while window[0] <= i - n:
            window.pop(0)
        if i >= n - 1:
            out[i] = values[window[0]]
    return out


def rolling_min(values, n):
    out = [None] * len(values)
    window = []
    for i, value in enumerate(values):
        while window and values[window[-1]] >= value:
            window.pop()
        window.append(i)
        while window[0] <= i - n:
            window.pop(0)
        if i >= n - 1:
            out[i] = values[window[0]]
    return out


def rolling_std(values, n):
    out = [None] * len(values)
    total = 0.0
    total_sq = 0.0
    for i, value in enumerate(values):
        total += value
        total_sq += value * value
        if i >= n:
            old = values[i - n]
            total -= old
            total_sq -= old * old
        if i >= n - 1:
            mean = total / n
            var = max(total_sq / n - mean * mean, 0.0)
            out[i] = math.sqrt(var)
    return out


def rsi(values, n=14):
    out = [None] * len(values)
    if len(values) < n + 1:
        return out
    gain = 0.0
    loss = 0.0
    for i in range(1, len(values)):
        change = values[i] - values[i - 1]
        up = change if change > 0 else 0.0
        down = -change if change < 0 else 0.0
        if i <= n:
            gain += up
            loss += down
        else:
            gain = (gain * (n - 1) + up) / n
            loss = (loss * (n - 1) + down) / n
        if i >= n:
            if loss == 0:
                out[i] = 100.0
            else:
                rel = gain / loss
                out[i] = 100.0 - 100.0 / (1.0 + rel)
    return out


def true_range(highs, lows, closes):
    out = [None] * len(highs)
    for i in range(len(highs)):
        if i == 0:
            out[i] = highs[i] - lows[i]
            continue
        prev = closes[i - 1]
        out[i] = max(highs[i] - lows[i], abs(highs[i] - prev), abs(lows[i] - prev))
    return out


def atr(highs, lows, closes, n=14):
    tr = true_range(highs, lows, closes)
    out = [None] * len(tr)
    total = 0.0
    for i, value in enumerate(tr):
        if i < n:
            total += value
            if i == n - 1:
                out[i] = total / n
        else:
            out[i] = (out[i - 1] * (n - 1) + value) / n
    return out


def macd(values, fast, slow, signal):
    fast_line = ema(values, fast)
    slow_line = ema(values, slow)
    line = [None] * len(values)
    for i in range(len(values)):
        if fast_line[i] is not None and slow_line[i] is not None:
            line[i] = fast_line[i] - slow_line[i]
    start = next((i for i, v in enumerate(line) if v is not None), None)
    sig = [None] * len(values)
    if start is not None:
        tail = ema([v for v in line if v is not None], signal)
        for offset, value in enumerate(tail):
            sig[start + offset] = value
    hist = [None] * len(values)
    for i in range(len(values)):
        if line[i] is not None and sig[i] is not None:
            hist[i] = line[i] - sig[i]
    return line, sig, hist


# -------------------------------------------------------------------- series
class Series:
    def __init__(self, symbol, bars):
        # Compact arrays: a run over several hundred symbols must fit in memory.
        self.symbol = symbol
        self.dates = [b["date"] for b in bars]
        self.index = {day: i for i, day in enumerate(self.dates)}
        self.close = array("d", (b["close"] for b in bars))
        self.high = array("d", (b["high"] for b in bars))
        self.low = array("d", (b["low"] for b in bars))
        self.open = array("d", (b["open"] for b in bars))
        self.volume = array("d", (b["volume"] for b in bars))
        self._cache = {}

    def _cached(self, key, build):
        value = self._cache.get(key)
        if value is None:
            value = build()
            self._cache[key] = value
        return value

    def sma(self, n):
        return self._cached(("sma", n), lambda: sma(self.close, n))

    def ema(self, n):
        return self._cached(("ema", n), lambda: ema(self.close, n))

    def rsi(self, n):
        return self._cached(("rsi", n), lambda: rsi(self.close, n))

    def atr(self, n):
        return self._cached(("atr", n), lambda: atr(self.high, self.low, self.close, n))

    def std(self, n):
        return self._cached(("std", n), lambda: rolling_std(self.close, n))

    def highest_high(self, n):
        return self._cached(("hh", n), lambda: rolling_max(self.high, n))

    def highest_close(self, n):
        return self._cached(("hc", n), lambda: rolling_max(self.close, n))

    def lowest_low(self, n):
        return self._cached(("ll", n), lambda: rolling_min(self.low, n))

    def macd(self, fast, slow, signal):
        return self._cached(
            ("macd", fast, slow, signal), lambda: macd(self.close, fast, slow, signal)
        )

    def position_for(self, day):
        """Index of the bar on this day, or the last one before it, or None."""
        i = self.index.get(day)
        if i is not None:
            return i
        i = bisect.bisect_right(self.dates, day) - 1
        return i if i >= 0 else None


# ---------------------------------------------------------------------- view
class View:
    """One symbol, seen at one day. Nothing after that day is readable."""

    __slots__ = ("series", "i")

    def __init__(self, series, i):
        self.series = series
        self.i = i

    # basic facts
    @property
    def symbol(self):
        return self.series.symbol

    @property
    def date(self):
        return self.series.dates[self.i]

    @property
    def close(self):
        return self.series.close[self.i]

    @property
    def high(self):
        return self.series.high[self.i]

    @property
    def low(self):
        return self.series.low[self.i]

    def close_at(self, back):
        i = self.i - back
        return self.series.close[i] if i >= 0 else None

    def closes(self, n=None):
        start = 0 if n is None else max(0, self.i + 1 - n)
        return self.series.close[start:self.i + 1]

    def highs(self, n):
        start = max(0, self.i + 1 - n)
        return self.series.high[start:self.i + 1]

    def lows(self, n):
        start = max(0, self.i + 1 - n)
        return self.series.low[start:self.i + 1]

    def at_least(self, n):
        return self.i + 1 >= n

    # indicators, all read at or before today
    def _read(self, values, back=0):
        i = self.i - back
        return values[i] if 0 <= i < len(values) else None

    def sma(self, n, back=0):
        return self._read(self.series.sma(n), back)

    def ema(self, n, back=0):
        return self._read(self.series.ema(n), back)

    def rsi(self, n=14, back=0):
        return self._read(self.series.rsi(n), back)

    def atr(self, n=14, back=0):
        return self._read(self.series.atr(n), back)

    def std(self, n, back=0):
        return self._read(self.series.std(n), back)

    def highest_high(self, n, back=0):
        return self._read(self.series.highest_high(n), back)

    def lowest_low(self, n, back=0):
        return self._read(self.series.lowest_low(n), back)

    def macd(self, fast=12, slow=26, signal=9, back=0):
        line, sig, hist = self.series.macd(fast, slow, signal)
        return self._read(line, back), self._read(sig, back), self._read(hist, back)

    def pct_return(self, n):
        past = self.close_at(n)
        if past is None or past <= 0:
            return None
        return (self.close / past - 1.0) * 100.0

    def volatility(self, n=20):
        closes = self.closes(n + 1)
        if len(closes) < n + 1:
            return None
        rets = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes)) if closes[i - 1] > 0]
        if len(rets) < 2:
            return None
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
        return math.sqrt(var) * math.sqrt(TRADING_DAYS) * 100.0


class UniverseView:
    """Every symbol in a universe, all seen at the same day."""

    def __init__(self, series_map, symbols, day):
        self.series_map = series_map
        self.symbols = [s for s in symbols if s in series_map]
        self.day = day
        self._views = {}

    def at(self, symbol):
        if symbol not in self._views:
            series = self.series_map.get(symbol)
            if series is None:
                self._views[symbol] = None
            else:
                i = series.position_for(self.day)
                self._views[symbol] = View(series, i) if i is not None else None
        return self._views[symbol]

    def ready(self, symbol, bars_needed):
        view = self.at(symbol)
        return view is not None and view.at_least(bars_needed)
