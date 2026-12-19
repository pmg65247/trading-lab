"""Donchian channel breakout.

Buy when the close clears the highest high of the last N bars. Sell when it
falls through the lowest low of the last M bars. Long only.
"""


class Strategy:
    name = "donchian_breakout"
    label = "Donchian breakout"
    universe = "basket"
    params = {"entry": 55, "exit": 20}
    grid = [
        {"entry": 55, "exit": 20},
        {"entry": 40, "exit": 15},
    ]
    note = (
        "Breakouts buy strength, but many breakouts fail. It pays more trades and more "
        "slippage than the average rule, and it is often whipsawed in sideways years."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.held = {}

    def targets(self, universe):
        out = {}
        entry_n, exit_n = self.params["entry"], self.params["exit"]
        for symbol in universe.symbols:
            view = universe.at(symbol)
            if view is None or not view.at_least(entry_n + 2):
                out[symbol] = 0.0
                continue
            upper = view.highest_high(entry_n, back=1)
            lower = view.lowest_low(exit_n, back=1)
            if upper is None or lower is None:
                out[symbol] = 0.0
                continue
            held = self.held.get(symbol, False)
            if not held and view.close > upper:
                held = True
            elif held and view.close < lower:
                held = False
            self.held[symbol] = held
            out[symbol] = 1.0 if held else 0.0
        return out
