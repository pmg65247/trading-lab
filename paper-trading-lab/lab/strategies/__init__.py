"""Strategy registry. Add a file, add one line here, done."""

from . import (
    bollinger,
    donchian,
    dual_momentum,
    ma_trend,
    macd_atr,
    pairs,
    rsi_reversion,
    sector_rotation,
    vol_scaled_trend,
)

STRATEGIES = [
    ma_trend.Strategy,
    donchian.Strategy,
    macd_atr.Strategy,
    rsi_reversion.Strategy,
    bollinger.Strategy,
    dual_momentum.Strategy,
    sector_rotation.Strategy,
    vol_scaled_trend.Strategy,
    pairs.Strategy,
]


def all_strategies():
    return list(STRATEGIES)
