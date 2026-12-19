# Survivors: the honest verdict

Ten candidates (nine rules and one trained model) ran on the same big data: 121 stocks
from today's S&P 500, daily bars from 1999-01-04 to 2026-12-10, $100,000 starting money,
5 bps commission and 10 bps slippage on every trade. Settings were fixed on 1999-2016,
and the scores below are the years after that: 2017-01-01 to 2026-12-10.

A rule survived only if it beat **buy-and-hold of the same tickers** out of sample, after
costs. Beating SPY is harder and not the bar here; SPY made +263.5% over those years.

| Candidate | Out of sample | Buy & hold | Verdict | Why |
|---|---|---|---|---|
| Dual momentum | +953.7% (26.8%/yr) | +260.5% | **keep** | The only rule ahead in both the split and the walk-forward test. Its win needs 121 names to choose from: on the ten-stock basket it lost. |
| Trained model, 25 unseen tickers | +224.7% | +388.8% | **drop** | Accuracy 56-57%, the same as always saying "up". It made less than holding those tickers, and less than SPY. |
| Moving-average trend | +155.7% (9.9%/yr) | +260.5% | **drop** | Below buy-and-hold on the big sample, as it was on the ten stocks. |
| RSI mean reversion | +83.5% (6.3%/yr) | +260.5% | **drop** | 6.3% a year and a -35% drawdown. No edge after costs. |
| Bollinger band reversion | +66.6% (5.3%/yr) | +260.5% | **drop** | 8,176 trades, and still behind buy-and-hold. Costs ate the small signal. |
| Donchian breakout | +66.4% (5.3%/yr) | +260.5% | **drop** | 5.3% a year against 13.8% for just holding the basket. |
| MACD + ATR stop | +63.7% (5.1%/yr) | +260.5% | **drop** | The best rule on the short list. On 27 years it is far behind the basket. |
| Volatility-scaled trend | +55.0% (4.5%/yr) | +260.5% | **drop** | 4.5% a year. The sizing did not turn a weak trend into a good one. |
| Sector rotation | +25.8% (2.3%/yr) | +260.5% | **drop** | Ten sector funds that all existed through the test, so no survivor bias here. It still lost. |
| Pairs (KO/PG) | +7.0% (0.7%/yr) | +260.5% | **drop** | Barely moved: 0.7% a year. Its tiny drawdown does not make up the gap. |

**The one survivor comes with a warning.** Dual momentum chooses the three strongest of
121 stocks every month. That list is today's S&P 500: the companies that failed, shrank
or were delisted are not in it. That bias helps every rule, and it helps a rule that buys
strength most of all. On the old ten-stock basket the same rule lost to buy-and-hold
(+52.7% against +142.7%), so its edge depends on a wide list, and that list is flattered.

## What this means

- **This is a research tool, not a money machine.** It reads free daily bars, simulates
  trades and writes a report. It cannot place an order and it does not know what happens
  next.
- **A list of today's big companies flatters any rule.** The winners are the ones that
  survived, so every backtest on such a list looks better than the market did at the
  time. Read any return here as an upper bound, not an average.
- **More data raises the odds a little. It cannot make them good.** The model saw 272,050
  rows from 437 tickers and still scored the same as guessing "up". A model fitted harder
  to the past usually does worse live.
- **Past returns are not a forecast.** One rule came out ahead. That is one result on one
  biased sample. It is a reason to watch it, not a reason to trust it.
- **Paper trading on a demo account is the only honest next step.** Run it forward on the
  fake $10,000 account, record the fills, and compare with buy-and-hold for a year before
  you believe anything. No real money belongs near this yet.

Nothing in this folder connects to a broker, holds real money or gives investment advice.
