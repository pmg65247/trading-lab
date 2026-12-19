"""Daily bars: download, cache, and a polite bulk loader.

Source: the public Yahoo Finance chart endpoint. No API key.

The endpoint returns daily bars for the whole listing when asked with an explicit
start date. We keep one CSV per symbol under data/cache/ and only download again
when the cached file is old or starts too late.

A bulk load writes data/load_report.txt with what worked and what failed.
"""

import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, "data", "cache")
REPORT_PATH = os.path.join(ROOT, "data", "load_report.txt")
UNIVERSE_PATH = os.path.join(ROOT, "data", "universe_us.txt")
CACHE_HOURS = 20
FIRST_CACHE_YEAR = 1990

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

FIELDS = ["date", "open", "high", "low", "close", "volume", "adj_close"]


class DataError(RuntimeError):
    pass


def _cache_path(symbol):
    return os.path.join(CACHE_DIR, symbol + ".csv")


def _meta_path(symbol):
    return os.path.join(CACHE_DIR, symbol + ".meta.json")


def _get(url, timeout=45):
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/html"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _fetch_daily(symbol, start_year):
    """Full daily history from 1 January of start_year. Raises DataError."""
    start = int(datetime(start_year, 1, 1, tzinfo=timezone.utc).timestamp())
    end = int(datetime.now(timezone.utc).timestamp())
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/%s"
        "?period1=%d&period2=%d&interval=1d&events=div%%2Csplits" % (symbol, start, end)
    )
    payload = json.loads(_get(url))
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise DataError("no data returned")
    chart = result[0]
    stamps = chart.get("timestamp") or []
    quote = chart["indicators"]["quote"][0]
    adj = chart["indicators"]["adjclose"][0]["adjclose"]
    rows = []
    for i, ts in enumerate(stamps):
        close = quote["close"][i]
        adj_close = adj[i]
        if close is None or adj_close is None or close <= 0:
            continue
        day = datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()
        factor = adj_close / close
        rows.append(
            {
                "date": day,
                "open": round((quote["open"][i] or close) * factor, 6),
                "high": round((quote["high"][i] or close) * factor, 6),
                "low": round((quote["low"][i] or close) * factor, 6),
                "close": round(adj_close, 6),
                "volume": quote["volume"][i] or 0,
                "adj_close": round(adj_close, 6),
            }
        )
    if not rows:
        raise DataError("only empty rows")
    return rows


def _write_meta(symbol, start_year, rows):
    with open(_meta_path(symbol), "w") as fh:
        json.dump(
            {
                "start_year": int(start_year),
                "rows": len(rows),
                "first": rows[0]["date"] if rows else None,
                "last": rows[-1]["date"] if rows else None,
                "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            },
            fh,
        )


def _read_meta(symbol):
    try:
        with open(_meta_path(symbol)) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _write_cache(symbol, rows, start_year):
    os.makedirs(CACHE_DIR, exist_ok=True)
    _write_meta(symbol, start_year, rows)
    path = _cache_path(symbol)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def read_cache(symbol):
    path = _cache_path(symbol)
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            rows.append(
                {
                    "date": row["date"],
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": int(float(row["volume"])),
                    "adj_close": float(row["adj_close"]),
                }
            )
    return rows


def _cache_state(symbol, start_year):
    """(fresh, rows). Fresh means recent and starting early enough."""
    path = _cache_path(symbol)
    if not os.path.exists(path):
        return False, []
    rows = read_cache(symbol)
    if not rows:
        return False, []
    recent = (time.time() - os.path.getmtime(path)) < CACHE_HOURS * 3600
    # The cache records the year it was asked for. A symbol that listed after that
    # year is fine: the file starts at its first day. Without that record, reload
    # once so an old, shorter cache cannot be mistaken for full history.
    meta = _read_meta(symbol)
    covered = meta.get("start_year", FIRST_CACHE_YEAR + 1) <= start_year
    return (recent and covered), rows


def load_bars(symbol, start_year=1998, refresh=False, verbose=True, retries=3):
    """Daily bars for one symbol, oldest first, from the first trading day of start_year."""
    if not refresh:
        fresh, rows = _cache_state(symbol, start_year)
        if fresh:
            if verbose:
                print("  %-8s cache  %5d bars  %s .. %s"
                      % (symbol, len(rows), rows[0]["date"], rows[-1]["date"]))
            return rows
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            rows = _fetch_daily(symbol, start_year)
            _write_cache(symbol, rows, start_year)
            if verbose:
                print("  %-8s fetch  %5d bars  %s .. %s"
                      % (symbol, len(rows), rows[0]["date"], rows[-1]["date"]))
            return rows
        except urllib.error.HTTPError as exc:
            last_error = "HTTP %s" % exc.code
            time.sleep(min(2.0 * attempt, 8.0) if exc.code == 429 else 1.0 * attempt)
        except (DataError, urllib.error.URLError, OSError, ValueError) as exc:
            last_error = str(exc)
            time.sleep(0.8 * attempt)
    _, rows = _cache_state(symbol, start_year)
    if rows:
        if verbose:
            print("  %-8s offline, using cache (%s)" % (symbol, last_error))
        return rows
    raise DataError("Could not get data for %s: %s" % (symbol, last_error))


def load_universe(cfg, symbols=None, start_year=None, refresh=False, verbose=True):
    """Load the chosen symbols. Returns {symbol: bars}."""
    if symbols is None:
        symbols = _default_symbols(cfg)
    if start_year is None:
        start_year = cfg.get("data", {}).get("start_year", 1998)
    data = {}
    for symbol in symbols:
        if symbol in data:
            continue
        data[symbol] = load_bars(symbol, start_year, refresh=refresh, verbose=verbose)
    return data


def _default_symbols(cfg):
    wanted = list(cfg["symbols"]) + list(cfg.get("sectors", []))
    if cfg.get("index_symbol"):
        wanted.append(cfg["index_symbol"])
    return wanted


def calendar_from(data):
    days = set()
    for rows in data.values():
        for row in rows:
            days.add(row["date"])
    return sorted(days)


# --------------------------------------------------------------- bulk loader
def fetch_many(symbols, start_year=1998, delay=0.35, retries=3, verbose=True,
               report_path=REPORT_PATH):
    """Fetch a list politely, one symbol at a time, and write a plain text report."""
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    loaded, cached, failed = [], [], []
    with open(report_path, "w", encoding="utf-8") as log:
        log.write("Bulk load: %s\n" % datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
        log.write("Symbols requested: %d, start year %d\n\n" % (len(symbols), start_year))
        for i, symbol in enumerate(symbols, 1):
            fresh, rows = _cache_state(symbol, start_year)
            if fresh:
                cached.append(symbol)
                line = "OK    %-10s cached  %5d bars  %s .. %s" % (
                    symbol, len(rows), rows[0]["date"], rows[-1]["date"])
                log.write(line + "\n")
                log.flush()
                if verbose and i % 25 == 0:
                    print("  %d/%d (cached %d)" % (i, len(symbols), len(cached)))
                continue
            try:
                rows = load_bars(symbol, start_year, refresh=True, verbose=False, retries=retries)
                loaded.append(symbol)
                line = "OK    %-10s fetched %5d bars  %s .. %s" % (
                    symbol, len(rows), rows[0]["date"], rows[-1]["date"])
            except DataError as exc:
                failed.append((symbol, str(exc)))
                line = "FAIL  %-10s %s" % (symbol, exc)
            log.write(line + "\n")
            log.flush()
            if verbose:
                print("  %d/%d  %s" % (i, len(symbols), line))
            time.sleep(delay)
        log.write("\nLoaded now: %d, already cached: %d, failed: %d\n" % (
            len(loaded), len(cached), len(failed)))
        if failed:
            log.write("\nFailed symbols:\n")
            for symbol, reason in failed:
                log.write("  %s  %s\n" % (symbol, reason))
    return {"loaded": loaded, "cached": cached, "failed": failed}


# ------------------------------------------------------------ universe lists
class _TableParser(HTMLParser):
    def __init__(self, table_id):
        super().__init__()
        self.table_id = table_id
        self.in_table = False
        self.depth = 0
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table" and attrs.get("id") == self.table_id:
            self.in_table, self.depth = True, 1
            return
        if not self.in_table:
            return
        if tag == "table":
            self.depth += 1
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if not self.in_table:
            return
        if tag in ("td", "th") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            self.depth -= 1
            if self.depth <= 0:
                self.in_table = False

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def sp500_symbols(refresh=False, path=UNIVERSE_PATH):
    """Current S&P 500 members from Wikipedia, cached as a text file.

    This list is today's members, so it is survivorship biased: companies that
    were removed or delisted are not in it.
    """
    if os.path.exists(path) and not refresh:
        with open(path) as fh:
            return [line.strip() for line in fh if line.strip()]
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    try:
        html = _get(url)
    except (urllib.error.URLError, OSError) as exc:
        raise DataError("Could not download the S&P 500 list: %s" % exc)
    parser = _TableParser("constituents")
    parser.feed(html)
    symbols = []
    for row in parser.rows:
        if not row:
            continue
        name = row[0].strip().upper().replace(".", "-")
        if re.fullmatch(r"[A-Z][A-Z0-9\-]{0,6}", name) and name != "SYMBOL":
            symbols.append(name)
    symbols = sorted(set(symbols))
    if len(symbols) < 400:
        raise DataError("S&P 500 list looked wrong (%d symbols)" % len(symbols))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\n".join(symbols) + "\n")
    return symbols


def big_universe(cfg, refresh_list=False):
    """S&P 500 plus index funds plus a few other markets, in that order."""
    symbols = sp500_symbols(refresh=refresh_list)
    for symbol in list(cfg.get("universe", {}).get("etfs", [])) + list(
        cfg.get("universe", {}).get("international", [])
    ):
        if symbol not in symbols:
            symbols.append(symbol)
    return symbols
