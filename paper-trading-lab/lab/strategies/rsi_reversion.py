"""RSI mean reversion.

Buy when RSI says the stock is oversold. Sell when it has come back to the
mean: RSI recovered, or the close is back above its 20-day average.
"""


class Strategy:
    name = "rsi_reversion"
    label = "RSI mean reversion"
    universe = "basket"
    params = {"rsi_len": 14, "entry": 30, "exit_rsi": 55, "exit_ma": 20}
    grid = [
        {"entry": 30},
        {"entry": 25},
    ]
    note = (
        "It buys falls, which works in quiet markets. In a long fall it keeps buying early "
        "and holds a losing stock, and it misses trends that never look oversold."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.held = {}

    def targets(self, universe):
        out = {}
        p = self.params
        for symbol in universe.symbols:
            view = universe.at(symbol)
            if view is None or not view.at_least(p["exit_ma"] + p["rsi_len"] + 2):
                out[symbol] = 0.0
                continue
            value = view.rsi(p["rsi_len"])
            mean = view.sma(p["exit_ma"])
            if value is None or mean is None:
                out[symbol] = 0.0
                continue
            held = self.held.get(symbol, False)
            if not held and value < p["entry"]:
                held = True
            elif held and (value > p["exit_rsi"] or view.close > mean):
                held = False
            self.held[symbol] = held
            out[symbol] = 1.0 if held else 0.0
        return out
