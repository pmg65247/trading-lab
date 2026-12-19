# Paper-trading research lab

Nine simple rules and one trained model, tested on daily bars for about 530 tickers
and up to 28 years, with the same costs and the same honesty rules. Nothing here
connects to a broker. All money is simulated.

**The one-line answer:** on data the model never saw, it made less than a plain
index fund, and its accuracy was no better than always saying "up". Eight of the nine
rules also lost to buy-and-hold after costs. Only dual momentum survived, and that win
rests on a list of today's winners.

**Where the verdict lives:** [SURVIVORS.md](SURVIVORS.md) has the one-line ruling for
each rule. The same table is the first thing at the top of `report.html`, above every
chart. The long report, the two holdout sets and the model detail follow below.

More data can raise the odds a little. It cannot make them good, and a model fitted
harder to the past usually does worse live.

## What was added in this round

- **A bigger data engine.** `run_data.py` downloads daily bars for the current S&P
  500 list, five index funds and 25 listings from other markets (Germany, the
  Netherlands, France, Switzerland, the UK, Japan, Hong Kong, Korea, Canada,
  Australia, Italy, Spain). Bars go back to 1998, or to the first day the free
  Yahoo endpoint has. 534 tickers were requested, 533 are cached, 1 failed
  (`ROG.SW`, HTTP 404). `data/load_report.txt` lists every symbol with its bar
  count and dates. 224 MB of CSV in `data/cache/`.
- **Two held-out sets, not one.** The years from 2017 on are never used to choose
  anything, and 25 tickers are kept out of model training completely. The model is
  scored on unseen years with seen tickers, and on unseen years with unseen tickers.
- **One trained model.** Logistic regression on 13 features a trader can name,
  predicting whether the price is higher in 20 trading days. It trained on 272,050
  rows from 437 tickers, 1999 to 2012 only.
- **The nine rules re-tested** on the big universe and long history. The last
  leaderboard was on ten stocks and ten years; this one is on 121 stocks and 27 years.

## The real numbers

Big run: 121 stocks, 1999-01-04 to 2026-12-10, $100,000, 5 bps commission and
10 bps slippage. In-sample 1999-2016, out-of-sample 2017-2026. Walk-forward chooses
settings on three years of past data and trades the next year.

| Rule | Out-of-sample | Per year | Worst drawdown | Return / drawdown | Walk-forward |
|---|---|---|---|---|---|
| **Dual momentum** | **+953.7%** | **26.8%** | -42.4% | **0.63** | **+3,096.5%** (14.9%/yr) |
| Moving-average trend (baseline) | +155.7% | 9.9% | -28.3% | 0.35 | +753.3% (9.0%/yr) |
| Pairs trade (KO/PG) | +7.0% | 0.7% | -2.4% | 0.29 | +14.2% (0.5%/yr) |
| Sector rotation | +25.8% | 2.3% | -12.0% | 0.19 | +67.9% (2.1%/yr) |
| RSI mean reversion | +83.5% | 6.3% | -35.1% | 0.18 | +257.2% (5.2%/yr) |
| Volatility-scaled trend | +55.0% | 4.5% | -27.2% | 0.17 | +323.8% (6.0%/yr) |
| Bollinger band reversion | +66.6% | 5.3% | -32.5% | 0.16 | +406.9% (6.7%/yr) |
| MACD + ATR trailing stop | +63.7% | 5.1% | -32.9% | 0.15 | +195.9% (4.5%/yr) |
| Donchian breakout | +66.3% | 5.3% | -35.8% | 0.15 | +194.2% (4.4%/yr) |
| **Buy & hold basket** | **+260.5%** | **13.8%** | -31.1% | 0.44 | +2,281.0% (13.6%/yr) |
| **SPY buy & hold** | **+263.5%** | **13.9%** | -33.7% | 0.41 | +749.2% (8.9%/yr) |

**Only one rule beat buy-and-hold out of sample: dual momentum.** It also beat it in
the walk-forward test, so it is not marked "fitted to the past". Every other rule
lost to the basket. Sector rotation, which trades ten sector funds and therefore has
no survivorship bias in its list, made +25.8% against SPY's +263.5%.

**The trained model**

| Where it was scored | Accuracy | Always saying "up" | Result |
|---|---|---|---|
| Training years (1999-2012) | 57.2% | 57.1% | about the same |
| Validation 2013-2016 | 59.2% | 59.2% | about the same |
| Unseen years, seen tickers | 56.2% | 56.3% | no better |
| **Unseen years, unseen tickers** | **57.1%** | **57.2%** | **no better** |

Money on the same unseen tickers and unseen years, equal weight, same costs:

| | Total return | Worst drawdown |
|---|---|---|
| Trained model | +224.7% | -37.9% |
| Moving-average baseline | +77.7% | -20.3% |
| Buy & hold those tickers | +388.8% | -33.4% |
| SPY buy & hold | +263.5% | -33.7% |

So the model made **less than buying and holding the same stocks, and less than a
plain index fund**. Its accuracy is the same as guessing "up" every time, which is
what you would expect from a model that has found no edge.

## Did the bigger sample change the answer?

Yes, for one rule, and no for the rest. On the same 2022-2026 window, with a fresh
$100,000:

| | Ten stocks | 121 stocks |
|---|---|---|
| Buy & hold basket | +107.4% | +73.2% |
| Moving-average trend | +75.5% | +32.7% |
| MACD + ATR | +47.3% | -18.4% |
| Bollinger reversion | +37.1% | +6.8% |
| Dual momentum | +46.0% | +170.8% |
| RSI reversion | +22.3% | +15.6% |

The earlier "best" rule (moving-average trend) made much less on the bigger sample.
Its edge over the ten stocks did not survive ten times the names. The one rule that
got better with more choice was dual momentum, which is exactly the rule most helped
by survivorship bias (see below). **The earlier ranking was not a stable result.**

## Survivorship reality

The ticker list is *today's* S&P 500. Companies that failed, shrank or were delisted
are not in it, and neither are the stocks that dropped out of the index. That is a
biased sample, and the direction of the bias is known: **it flatters results.** The
survivors are the ones that did well, so every rule that buys strength or holds a
basket looks better than an investor could have done at the time. Dual momentum's
result should be read with that in mind. The sector rotation rule uses funds that
have existed the whole time, and it did poorly, which is a useful check on how much
of the momentum result is the sample rather than the rule.

## What to run

Needs Python 3.9 or newer. No packages to install.

```bash
python3 run_data.py --set big        # download ~534 tickers (about 10 minutes)
python3 run_data.py --set big --limit 150 --offset 150   # continue a long load
python3 run_backtest.py              # the big test, about 4 minutes, report.html
python3 run_backtest.py --max-symbols 60   # quicker look, smaller sample
python3 run_backtest.py --no-model   # rules only
python3 run_backtest.py --profile small    # the old ten-stock test
python3 run_metrics.py AAPL          # numbers and rule reads for any ticker
python3 run_paper.py                 # advance the dual-momentum account
python3 run_paper.py --rule ma_trend   # advance the baseline account (first run creates it)
python3 run_paper.py --reset         # start the dual-momentum account over
```

The bulk loader sleeps 0.35 s between downloads, retries three times, skips symbols
already cached, and writes `data/load_report.txt`. If a run is cut short, run the
same command again and it continues.

Files: `SURVIVORS.md` (the verdict, one line per rule), `report.html` (the same table at
the top, then the long report), `out/leaderboard.csv`, `out/trades.csv`,
`out/model.json`, `logs/dual_momentum/`, `logs/ma_trend/`, `data/load_report.txt`,
`data/universe_us.txt`.

`run_paper.py` needs no arguments: it reads the rule from `config.json`. Each rule writes
to `logs/<rule>/`: state, signals, fills and equity. On a fresh copy it starts that
rule's $10,000 account at 2026-01-02, replays every close and writes the fills. Run it
again and it only adds trading days it has not seen.

## The trained model, in detail

- Predicts one thing: will this stock's adjusted close be higher in 20 trading days?
- Inputs: distance from the 20, 50 and 200-day averages, the 50/200 cross, RSI(14),
  ATR as a share of price, 5/20/60/250-day returns, closeness to the 52-week high,
  20-day volatility, and SPY's distance from its 200-day average.
- Trained by mini-batch gradient descent on rows sampled every fifth day from 1999
  to 2012. Nothing after 2012 was used to fit it. The probability cut-off was chosen
  on 2013-2016 only (it chose 0.50).
- Trades: when the chance of a rise is above the cut-off, it holds the stock for 20
  trading days, equal weight across its universe. No shorting, no leverage.
- Weights are in `out/model.json` and in the report, so you can see what it leans on.

## The nine rules

| Rule | What it does |
|---|---|
| Moving-average trend | 50-day crosses above 200-day, exit below the 200-day |
| Donchian breakout | buy a 55-day high, exit a 20-day low |
| MACD + ATR stop | MACD cross in, ATR trailing stop out |
| RSI reversion | buy RSI below 30, sell back at the mean |
| Bollinger reversion | buy below the lower band, sell at the middle |
| Dual momentum | top 3 six-month returns, cash when all are negative |
| Sector rotation | top 3 sector funds by three-month return |
| Volatility-scaled trend | trend filter, position sized by ATR |
| Pairs (KO/PG) | buy the cheap leg when the ratio is stretched, long only |

Add a strategy: copy a file in `lab/strategies/`, give the class `name`, `label`,
`universe`, `params`, `grid` and `note`, write `targets(self, universe)` returning
`{symbol: 0..1}`, and add one line to `lab/strategies/__init__.py`. A strategy only
receives a `View` that stops at today's bar.

## Read any ticker

```bash
python3 run_metrics.py AAPL
```

Prints trend direction, distance from the 20/50/200-day averages, RSI(14), ATR(14)
and ATR as a share of price, 20 and 60-day volatility, 3/6/12-month returns, and each
rule's current BUY / HOLD / SELL / FLAT read. Any ticker works; the rules that need
a basket print `n/a` for symbols outside their set.

## Settings (`config.json`)

| Setting | Meaning | Default |
|---|---|---|
| `data.start_year` | First year downloaded | 1998 |
| `data.delay_seconds` | Pause between downloads | 0.35 |
| `universe.big_max_symbols` | Stocks in the big test | 120 |
| `universe.holdout_every` | Every Nth ticker kept out of training | 5 |
| `profiles.big.start_date` | Start of the big test | 1999-01-04 |
| `profiles.big.in_sample_end` | Last in-sample day | 2016-12-31 |
| `starting_cash` | Starting balance for every run | 100000 |
| `costs.*` | Commission and slippage, 1 bps = 0.01% | 5.0 / 10.0 |
| `strategy.position_size_pct` | Share of equity per full position | 10.0 |
| `paper.rule` | Rule the paper account trades | dual_momentum |
| `model.train_end` / `validation_end` | Train and validation cut-offs | 2012 / 2016 |
| `model.epochs`, `learning_rate`, `batch` | Training settings | 15, 0.08, 256 |

Set both cost settings to 0 and the run prints a warning and labels the zero-cost
result as a comparison only.

## The paper account

Two fake accounts run side by side, one folder each. Both started on 2026-01-02 with
$10,000.

| Rule | Folder | Equity on 2026-12-10 | Fills |
|---|---|---|---|
| **Dual momentum** (default) | `logs/dual_momentum/` | $10,140.05 | 23 |
| Moving-average baseline | `logs/ma_trend/` | $9,852.04 | 10 |

`python3 run_paper.py` advances the dual-momentum account. Run
`python3 run_paper.py --rule ma_trend` to advance the baseline. The first baseline run
creates `logs/ma_trend/` and replays the same dates. Each folder holds
`paper_state.json`, `paper_signals.csv`, `paper_fills.csv` and `paper_equity.csv`.
No orders go anywhere.

`--reset` deletes only that rule's four files, so a baseline reset cannot touch the
dual-momentum history. The account still refuses to switch rule in place, because a
half-and-half log would be dishonest. Starting on dual momentum is not a promise: one
rule came out ahead on one biased sample.

## On TradingView

TradingView cannot run this Python lab. Its language, Pine Script, can show the same
rules and send alerts, but Pine cannot place orders in TradingView's paper account.
You place those fills yourself, by hand, at the next open. The lab also fills at the
next open, so the comparison stays fair.

Two scripts are in `tradingview/`:

| File | What it does |
|---|---|
| `dual_momentum.pine` | Ranks the 10-stock basket, shows the current target (up to the top 3), and alerts when it changes |
| `ma_trend.pine` | Marks 50/200-day cross entries and 200-day exits for the chart's symbol |

1. Make a free TradingView account and open a chart at tradingview.com/chart.
2. Click **Trade** (top right), pick **Paper Trading**, then **Connect**. The simulator
   is free and needs no broker. It starts with $100,000 and no commissions. To match
   the lab, click the account name, open the gear, choose **Reset account**, set the
   balance to 10,000, and add a 0.05% commission. The lab also charges 10 bps of
   slippage, which your fill price shows.
3. Open the Pine Editor (bottom panel), paste a script, click **Save**, then
   **Add to chart**. Use a daily chart.
4. For dual momentum, the table shows each stock's 126-day return at the last rebalance
   and whether it is in the current target. Create an alert with **Condition** = Paper
   lab: dual momentum, **Trigger** = Any alert() function call, **Frequency** = Once
   per bar close. When it fires, sell what left the basket and buy what entered, about
   10% of equity per name.
5. For the baseline, add `ma_trend.pine` to each of the 10 daily charts. Green marks a
   buy, red marks a sell. Buy about 10% of equity per name and set an alert on each
   chart, once per bar close.
6. Use **Bar Replay** to step through history one day at a time.
7. The scripts show the state after the latest close. The paper account fills at the
   next open, so it can be one day behind. `python3 run_metrics.py AAPL` shows the
   same indicators for a chart check.

Notes:

- Turn on **Adjust data for dividends** in the symbol settings, so the chart matches the
  dividend-adjusted prices in the lab.
- The basket is the `symbols` list in `config.json`. The script inputs let you change it.
- The scripts ignore signals before the account date (2026-01-02), like the paper
  account, so they will not pick up a cross that happened before that date. The
  dual-momentum script needs 126 bars of history before the start date; load more
  history by scrolling left.
- I could not compile the scripts here. Paste one into the Pine Editor and click
  **Save** before you use it.

## What this is not

- **It is not fast.** One price per day, no intraday bars, no order book, no news.
  A signal is filled at the next day's open.
- **It has no live data feed and no broker.** Data comes from a free public endpoint,
  cached on disk. The paper account is a simulation, not a demo broker login.
- **It is not investment advice.** Nothing here is a recommendation, and the reads
  printed for a ticker are rule states, not signals to act on.
- **Past results do not predict future results.** The walk-forward test and the two
  holdout sets are stronger checks, not guarantees. A model fitted harder to the
  past usually does worse live, and this one did worse on data it had never seen.
- **It is not a quant firm system and does not claim to be.** No deep learning, no
  price prediction, no portfolio optimiser.
- **It has survivorship bias.** The ticker list is today's S&P 500, so the failures
  and the delisted names are missing, and that flatters every result.
- **It leaves things out**: taxes, borrow costs, shorting, leverage, partial fills,
  dividends timing on fills, and companies that shrank or delisted.
- **A bigger library is not more money.** Nine rules with two settings each is
  eighteen chances for one to look good by luck, and the one that survived the
  bigger sample is also the one the biased sample helps most.
