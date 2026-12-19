"""One trained model, kept simple and explainable.

Logistic regression on eleven named features. It predicts one thing: will this
stock's price be higher in 20 trading days than it is today? The model is trained
on older years only, and scored on two kinds of data it never saw: later years,
and a group of tickers kept out of training.

No deep learning, no hidden layers, no prediction of prices.
"""

import json
import math
import os
import random
from array import array

from .views import Series

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(ROOT, "out", "model.json")

FEATURES = [
    ("trend_200", "close vs 200-day average"),
    ("trend_50", "close vs 50-day average"),
    ("cross_50_200", "50-day average vs 200-day average"),
    ("dist_20", "close vs 20-day average"),
    ("rsi_14", "RSI(14), centred on 50"),
    ("atr_pct", "ATR(14) as a share of price"),
    ("ret_5", "5-day return"),
    ("ret_20", "20-day return"),
    ("ret_60", "60-day return"),
    ("ret_250", "250-day return"),
    ("above_52w", "close vs its 52-week high"),
    ("vol_20", "20-day volatility, a year"),
    ("market_trend", "SPY close vs its 200-day average"),
]
N_FEATURES = len(FEATURES)


def _sigmoid(z):
    if z < -35.0:
        return 0.0
    if z > 35.0:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def _volatility(closes, n=20):
    if len(closes) < n + 1:
        return None
    rets = [closes[i] / closes[i - 1] - 1.0 for i in range(len(closes) - n, len(closes))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252.0) * 100.0


def market_series(bars_map, symbol):
    """SPY trend by date: close / 200-day average - 1."""
    series = Series(symbol, bars_map[symbol])
    sma = series.sma(200)
    return series, {series.dates[i]: series.close[i] / sma[i] - 1.0
                    for i in range(len(sma)) if sma[i]}


def feature_row(series, i, market, market_trend):
    """Eleven numbers for one symbol-day, or None if history is short."""
    if i < 250:
        return None
    close = series.close[i]
    sma20 = series.sma(20)[i]
    sma50 = series.sma(50)[i]
    sma200 = series.sma(200)[i]
    rsi = series.rsi(14)[i]
    atr = series.atr(14)[i]
    if None in (sma20, sma50, sma200, rsi, atr) or close <= 0:
        return None
    vol = _volatility(series.close, 20)
    if vol is None:
        return None
    trend = market_trend.get(series.dates[i])
    if trend is None:
        return None
    base = series.close[i - 250]
    if base <= 0 or series.close[i - 20] <= 0 or series.close[i - 60] <= 0:
        return None
    high_52w = series.highest_close(252)[i]
    if not high_52w:
        return None
    return [
        close / sma200 - 1.0,
        close / sma50 - 1.0,
        sma50 / sma200 - 1.0,
        close / sma20 - 1.0,
        (rsi - 50.0) / 50.0,
        atr / close * 100.0,
        (close / series.close[i - 5] - 1.0) * 100.0,
        (close / series.close[i - 20] - 1.0) * 100.0,
        (close / series.close[i - 60] - 1.0) * 100.0,
        (close / base - 1.0) * 100.0,
        close / high_52w - 1.0,
        vol,
        trend,
    ]


def build_rows(series, market, market_trend, start, end, step, label_days):
    """Training or scoring rows for one symbol, between two dates, streamed."""
    rows = []
    labels = []
    dates = []
    n = len(series.dates)
    for i in range(250, n - label_days, step):
        day = series.dates[i]
        if day < start:
            continue
        if day > end:
            break
        row = feature_row(series, i, market, market_trend)
        if row is None:
            continue
        rows.append(row)
        labels.append(1 if series.close[i + label_days] > series.close[i] else 0)
        dates.append(day)
    return rows, labels, dates


class LogisticModel:
    def __init__(self, weights, bias, means, stds, meta=None):
        self.weights = weights
        self.bias = bias
        self.means = means
        self.stds = stds
        self.meta = meta or {}

    def predict(self, row):
        z = self.bias
        for j, value in enumerate(row):
            z += self.weights[j] * (value - self.means[j]) / self.stds[j]
        return _sigmoid(z)

    def coefficients(self):
        return [(FEATURES[j][0], FEATURES[j][1], self.weights[j]) for j in range(N_FEATURES)]

    def save(self, path=MODEL_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(
                {
                    "features": [{"name": n, "meaning": m} for n, m in FEATURES],
                    "weights": self.weights,
                    "bias": self.bias,
                    "means": self.means,
                    "stds": self.stds,
                    "meta": self.meta,
                },
                fh,
                indent=2,
            )
        return path


def train(rows, labels, epochs=15, learning_rate=0.08, l2=0.001, batch=256, seed=7):
    """Logistic regression by mini-batch gradient descent, with a decaying step."""
    n = len(rows)
    if n < 1000:
        raise ValueError("not enough training rows: %d" % n)
    means = [0.0] * N_FEATURES
    stds = [1.0] * N_FEATURES
    for j in range(N_FEATURES):
        total = 0.0
        for row in rows:
            total += row[j]
        means[j] = total / n
        var = 0.0
        for row in rows:
            d = row[j] - means[j]
            var += d * d
        stds[j] = math.sqrt(var / n) or 1.0

    weights = [0.0] * N_FEATURES
    bias = 0.0
    order = list(range(n))
    rnd = random.Random(seed)
    for epoch in range(epochs):
        rnd.shuffle(order)
        step = learning_rate / (1.0 + epoch * 0.15)
        for start in range(0, n, batch):
            grad = [0.0] * N_FEATURES
            grad_bias = 0.0
            count = 0
            for idx in order[start:start + batch]:
                row = rows[idx]
                z = bias
                for j in range(N_FEATURES):
                    z += weights[j] * (row[j] - means[j]) / stds[j]
                error = _sigmoid(z) - labels[idx]
                grad_bias += error
                count += 1
                for j in range(N_FEATURES):
                    grad[j] += error * (row[j] - means[j]) / stds[j]
            for j in range(N_FEATURES):
                weights[j] -= step * (grad[j] / count + l2 * weights[j])
            bias -= step * grad_bias / count
    return LogisticModel(weights, bias, means, stds)


def accuracy(model, rows, labels):
    if not rows:
        return {"n": 0, "accuracy": 0.0, "base_rate": 0.0, "brier": 0.0}
    correct = 0
    up = 0
    brier = 0.0
    for row, label in zip(rows, labels):
        p = model.predict(row)
        if (p >= 0.5) == bool(label):
            correct += 1
        if label:
            up += 1
        brier += (p - label) ** 2
    n = len(rows)
    return {
        "n": n,
        "accuracy": correct / n * 100.0,
        "base_rate": up / n * 100.0,
        "brier": brier / n,
    }


def predictions_for(series_map, model, start, end, market_trend):
    """Predicted chance of a rise, one array per symbol, aligned to its bars."""
    out = {}
    for symbol, series in series_map.items():
        values = array("d", [-1.0]) * len(series.dates)
        n = len(series.dates)
        for i in range(250, n):
            day = series.dates[i]
            if day < start:
                continue
            if day > end:
                break
            row = feature_row(series, i, None, market_trend)
            if row is None:
                continue
            values[i] = model.predict(row)
        out[symbol] = values
    return out


class ModelRule:
    """Trades the model's signal: enter when the chance of a rise clears the bar,
    hold for the label's horizon (20 trading days), then look again."""

    name = "trained_model"
    label = "Trained logistic model"

    def __init__(self, predictions, threshold=0.55, hold_days=20):
        self.predictions = predictions
        self.threshold = threshold
        self.hold_days = hold_days
        self.exit_at = {}

    def targets(self, universe):
        out = {}
        for symbol in universe.symbols:
            view = universe.at(symbol)
            values = self.predictions.get(symbol)
            if view is None or values is None:
                out[symbol] = 0.0
                continue
            i = view.i
            exit_at = self.exit_at.get(symbol)
            if exit_at is not None and i < exit_at:
                out[symbol] = 1.0
                continue
            if exit_at is not None:
                self.exit_at.pop(symbol, None)
            value = values[i] if i < len(values) else -1.0
            if value >= self.threshold:
                self.exit_at[symbol] = i + self.hold_days
                out[symbol] = 1.0
            else:
                out[symbol] = 0.0
        return out
