"""MACD cross with an ATR trailing stop.

Buy when the MACD line crosses above its signal line. Once in, keep a stop a
few ATRs below the highest close since entry, and sell if the close touches it.
"""


class Strategy:
    name = "macd_atr"
    label = "MACD cross + ATR trailing stop"
    universe = "basket"
    params = {"fast": 12, "slow": 26, "signal": 9, "atr": 14, "stop_mult": 3.0}
    grid = [
        {"stop_mult": 2.5},
        {"stop_mult": 3.5},
    ]
    note = (
        "The trailing stop protects open profit, but a stop tight enough to help also "
        "gets hit by normal noise, so it trades often and gives up some upside."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.state = {}

    def targets(self, universe):
        out = {}
        p = self.params
        for symbol in universe.symbols:
            view = universe.at(symbol)
            if view is None or not view.at_least(p["slow"] + p["signal"] + 2):
                out[symbol] = 0.0
                continue
            _, _, hist = view.macd(p["fast"], p["slow"], p["signal"])
            _, _, hist_prev = view.macd(p["fast"], p["slow"], p["signal"], back=1)
            atr = view.atr(p["atr"])
            if hist is None or hist_prev is None or atr is None:
                out[symbol] = 0.0
                continue
            state = self.state.setdefault(symbol, {"held": False, "peak": 0.0, "stop": 0.0})
            if not state["held"]:
                if hist_prev <= 0.0 and hist > 0.0:
                    state["held"] = True
                    state["peak"] = view.close
                    state["stop"] = view.close - p["stop_mult"] * atr
            else:
                state["peak"] = max(state["peak"], view.close)
                state["stop"] = max(state["stop"], state["peak"] - p["stop_mult"] * atr)
                if view.close < state["stop"]:
                    state["held"] = False
            out[symbol] = 1.0 if state["held"] else 0.0
        return out
