"""Moving-average trend, the baseline rule.

Buy when the fast average crosses above the slow average. Sell when the close
drops below the exit average. Long only, one position per stock.
"""


class Strategy:
    name = "ma_trend"
    label = "Moving-average trend (baseline)"
    universe = "basket"
    params = {"fast": 50, "slow": 200, "exit_ma": 200}
    grid = [
        {"fast": 50, "slow": 200, "exit_ma": 200},
        {"fast": 30, "slow": 150, "exit_ma": 150},
    ]
    note = (
        "Waits for a slow trend to start, so it enters late and sits in cash while a trend "
        "restarts. It avoids the worst falls but misses long rallies."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.held = {}

    def targets(self, universe):
        out = {}
        fast_n, slow_n, exit_n = self.params["fast"], self.params["slow"], self.params["exit_ma"]
        for symbol in universe.symbols:
            view = universe.at(symbol)
            if view is None or not view.at_least(slow_n + 2):
                out[symbol] = 0.0
                continue
            fast = view.sma(fast_n)
            fast_prev = view.sma(fast_n, 1)
            slow = view.sma(slow_n)
            slow_prev = view.sma(slow_n, 1)
            exit_ma = view.sma(exit_n)
            if None in (fast, fast_prev, slow, slow_prev, exit_ma):
                out[symbol] = 0.0
                continue
            held = self.held.get(symbol, False)
            if not held and fast_prev <= slow_prev and fast > slow:
                held = True
            elif held and view.close < exit_ma:
                held = False
            self.held[symbol] = held
            out[symbol] = 1.0 if held else 0.0
        return out
