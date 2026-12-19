"""Pairs trade on two related stocks (KO and PG).

Compare the two prices. When one is unusually cheap against the other, buy the
cheap one and hold cash in the other. Close the trade when the ratio is back
near its average. Long only: this version never shorts, so it is not market
neutral and it still carries market risk.
"""

import math


class Strategy:
    name = "pairs_ko_pg"
    label = "Pairs trade (KO / PG), long only"
    universe = "basket"
    scope = "basket"
    params = {"a": "KO", "b": "PG", "window": 60, "z_entry": 1.0, "z_exit": 0.25}
    grid = [
        {"z_entry": 1.0},
        {"z_entry": 1.5},
    ]
    note = (
        "A long-only pairs trade can only profit when the cheap leg rises. "
        "The two stocks also share market risk, so the pair is not a hedge here."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.leg = None

    def _zscore(self, universe):
        p = self.params
        a = universe.at(p["a"])
        b = universe.at(p["b"])
        if a is None or b is None:
            return None
        n = min(p["window"], len(a.closes()), len(b.closes()))
        if n < 10:
            return None
        closes_a = a.closes(n)
        closes_b = b.closes(n)
        if any(c <= 0 for c in closes_a) or any(c <= 0 for c in closes_b):
            return None
        ratio = [math.log(ca / cb) for ca, cb in zip(closes_a, closes_b)]
        mean = sum(ratio) / len(ratio)
        var = sum((r - mean) ** 2 for r in ratio) / (len(ratio) - 1)
        sd = math.sqrt(var)
        if sd <= 0:
            return None
        return (ratio[-1] - mean) / sd

    def targets(self, universe):
        p = self.params
        z = self._zscore(universe)
        if z is None:
            self.leg = None
        elif self.leg is None:
            if z <= -p["z_entry"]:
                self.leg = p["a"]
            elif z >= p["z_entry"]:
                self.leg = p["b"]
        elif abs(z) <= p["z_exit"]:
            self.leg = None
        return {symbol: (1.0 if symbol == self.leg else 0.0) for symbol in universe.symbols}
