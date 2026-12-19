"""Dual momentum.

Rank the basket by the last six months of return. Hold the top few that are
still positive, and go to cash when all of them are negative. It rebalances
once a month, not every day.
"""


class Strategy:
    name = "dual_momentum"
    label = "Dual momentum (rank and cash)"
    universe = "basket"
    scope = "basket"
    params = {"lookback": 126, "top": 3, "rebalance_days": 21}
    grid = [
        {"lookback": 126, "top": 3},
        {"lookback": 189, "top": 2},
    ]
    note = (
        "It picks the strongest stocks, so it can ride a leader. The rank changes often, "
        "it pays costs on each change, and the lookback is a setting chosen on past data."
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
            positive = [symbol for symbol, score in ranked if score > 0]
            self.holdings = set(positive[: p["top"]])
        return {symbol: (1.0 if symbol in self.holdings else 0.0) for symbol in universe.symbols}
