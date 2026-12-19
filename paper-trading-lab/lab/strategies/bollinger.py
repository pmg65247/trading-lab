"""Bollinger band reversion.

Buy when the close drops below the lower band. Sell when it is back at the
middle band. This is the same idea as RSI reversion, with a different trigger.
"""


class Strategy:
    name = "bollinger_reversion"
    label = "Bollinger band reversion"
    universe = "basket"
    params = {"window": 20, "k": 2.0}
    grid = [
        {"window": 20},
        {"window": 30},
    ]
    note = (
        "It buys sharp drops below the band, which are often followed by a bounce. "
        "In a real downtrend the bounce does not come, so losses can run."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.held = {}

    def targets(self, universe):
        out = {}
        p = self.params
        for symbol in universe.symbols:
            view = universe.at(symbol)
            if view is None or not view.at_least(p["window"] + 2):
                out[symbol] = 0.0
                continue
            mean = view.sma(p["window"])
            spread = view.std(p["window"])
            if mean is None or spread is None:
                out[symbol] = 0.0
                continue
            lower = mean - p["k"] * spread
            held = self.held.get(symbol, False)
            if not held and view.close < lower:
                held = True
            elif held and view.close >= mean:
                held = False
            self.held[symbol] = held
            out[symbol] = 1.0 if held else 0.0
        return out
