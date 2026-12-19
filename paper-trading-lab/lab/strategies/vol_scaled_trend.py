"""Volatility-scaled trend.

Stay long while the 50-day average is above the 200-day average, but make the
position smaller when the stock is jumpy (big ATR) and bigger when it is calm,
so each position risks a similar amount. Long only.
"""


class Strategy:
    name = "vol_scaled_trend"
    label = "Volatility-scaled trend"
    universe = "basket"
    params = {"fast": 50, "slow": 200, "atr_len": 14, "risk_pct": 4.0, "atr_mult": 2.0}
    grid = [
        {"risk_pct": 3.0},
        {"risk_pct": 5.0},
    ]
    note = (
        "Sizing by ATR keeps the risk per stock similar, which smooths the ride. "
        "It still only makes money when the trend holds, and it trades more to resize."
    )

    def __init__(self, params=None):
        self.params = {**self.params, **(params or {})}
        self.held = {}

    def targets(self, universe):
        out = {}
        p = self.params
        for symbol in universe.symbols:
            view = universe.at(symbol)
            if view is None or not view.at_least(p["slow"] + 2):
                out[symbol] = 0.0
                continue
            fast = view.sma(p["fast"])
            slow = view.sma(p["slow"])
            atr = view.atr(p["atr_len"])
            if fast is None or slow is None or atr is None or view.close <= 0:
                out[symbol] = 0.0
                continue
            held = fast > slow
            self.held[symbol] = held
            if not held:
                out[symbol] = 0.0
                continue
            atr_pct = atr / view.close * 100.0
            if atr_pct <= 0:
                out[symbol] = 0.0
                continue
            size = p["risk_pct"] / (p["atr_mult"] * atr_pct)
            out[symbol] = min(1.0, max(0.05, size))
        return out
