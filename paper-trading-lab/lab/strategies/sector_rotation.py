"""Relative strength rotation across sector funds.

Rank a set of sector funds by the last three months of return and hold the top
three. It rebalances once a month. This one trades sector funds, not the ten
stocks, so its numbers are not directly comparable with the others.
"""


class Strategy:
    name = "sector_rotation"
    label = "Sector rotation (top 3)"
    universe = "sectors"
    scope = "basket"
    params = {"lookback": 63, "top": 3, "rebalance_days": 21}
    grid = [
        {"lookback": 63, "top": 3},
        {"lookback": 42, "top": 3},
    ]
    note = (
        "It always holds the strongest sectors, so it stays invested and takes market "
        "falls with the leaders. Its universe is sector funds, not the ten stocks."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.holdings = set()
        self.days_since = 10 ** 6

    def targets(self, universe):
        p = self.params
        self.days_since += 1
        if self.days_since >= p["rebalance_days"]:
            self.days_since = 0
            scores = {}
            for symbol in universe.symbols:
                view = universe.at(symbol)
                if view is None or not view.at_least(p["lookback"] + 2):
                    continue
                score = view.pct_return(p["lookback"])
                if score is not None:
                    scores[symbol] = score
            ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
            self.holdings = {symbol for symbol, _ in ranked[: p["top"]]}
        return {symbol: (1.0 if symbol in self.holdings else 0.0) for symbol in universe.symbols}
