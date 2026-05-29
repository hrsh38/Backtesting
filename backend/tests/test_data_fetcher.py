"""End-to-end verification of IntradayDataFetcher against live Databento data.

Run from the repo root:
    python -m backend.tests.test_data_fetcher

Fetches one normal trading week (Mon 2024-01-08 .. Fri 2024-01-12, no US holiday)
of ES bars and checks shape, columns, timezone, session windows, and the Parquet
cache. Makes a small real Databento request (a few KB of ohlcv-1m) the first time.
"""

import logging
import sys

import pandas as pd

from backend.services.data_fetcher import OHLCV_COLUMNS, IntradayDataFetcher

START = "2024-01-08"  # Monday
END = "2024-01-12"  # Friday

_RTH_OPEN_MIN = 9 * 60 + 30
_RTH_CLOSE_MIN = 16 * 60
_BREAK_START_MIN = 17 * 60
_BREAK_END_MIN = 18 * 60


def _minutes(s: pd.Series):
    return s.dt.hour * 60 + s.dt.minute


def _check(label: str, cond: bool, detail: str = "") -> bool:
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' -> ' + detail) if detail else ''}")
    return cond


def run() -> bool:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    fetcher = IntradayDataFetcher()
    ok = True

    print("\n== ES 15min RTH, 2024-01-08..2024-01-12 ==")
    df = fetcher.get("ES", "15min", START, END, session="RTH")
    print(df.head(3).to_string())
    print("  ...")
    print(df.tail(3).to_string())
    print(f"  shape={df.shape}, dtypes:\n{df.dtypes.to_string()}")

    ok &= _check("columns exact", list(df.columns) == OHLCV_COLUMNS, str(list(df.columns)))
    ok &= _check("non-empty", len(df) > 0, f"{len(df)} rows")
    ok &= _check(
        "datetime tz = US/Eastern",
        str(df["datetime"].dt.tz) in ("America/New_York", "US/Eastern"),
        str(df["datetime"].dt.tz),
    )
    ok &= _check("volume is integer", pd.api.types.is_integer_dtype(df["volume"]))
    ok &= _check(
        "OHLC are floats",
        all(pd.api.types.is_float_dtype(df[c]) for c in ["open", "high", "low", "close"]),
    )

    mins = _minutes(df["datetime"])
    ok &= _check(
        "all bars within RTH 09:30-16:00",
        bool(((mins >= _RTH_OPEN_MIN) & (mins < _RTH_CLOSE_MIN)).all()),
        f"min={mins.min()}, max={mins.max()}",
    )
    ok &= _check(
        "weekdays only (Mon-Fri)",
        bool((df["datetime"].dt.dayofweek <= 4).all()),
    )
    # 6.5h RTH * 4 bars/h = 26 bars/day * 5 days = 130 (allow small slack).
    ok &= _check("~130 RTH 15m bars for the week", 120 <= len(df) <= 130, f"{len(df)}")
    ok &= _check(
        "ES prices plausible (3000-8000)",
        bool((df["close"].between(3000, 8000)).all()),
        f"close range {df['close'].min():.2f}-{df['close'].max():.2f}",
    )
    ok &= _check(
        "OHLC sane (low<=open/close<=high)",
        bool(((df["low"] <= df[["open", "close"]].min(axis=1)) &
              (df["high"] >= df[["open", "close"]].max(axis=1))).all()),
    )

    print("\n== Parquet cache hit on second call ==")
    cache_path = fetcher._cache_path("ES", "15min", "RTH",
                                     pd.Timestamp(START).date(), pd.Timestamp(END).date())
    df2 = fetcher.get("ES", "15min", START, END, session="RTH")
    ok &= _check("cache file written", cache_path.exists(), cache_path.name)
    ok &= _check("cached frame identical", df.equals(df2))

    print("\n== ETH returns more bars than RTH (same week) ==")
    eth = fetcher.get("ES", "15min", START, END, session="ETH")
    ok &= _check("ETH > RTH bar count", len(eth) > len(df), f"ETH={len(eth)} vs RTH={len(df)}")
    eth_mins = _minutes(eth["datetime"])
    ok &= _check(
        "no bars in 17:00-18:00 maintenance break",
        bool((~((eth_mins >= _BREAK_START_MIN) & (eth_mins < _BREAK_END_MIN))).all()),
    )
    ok &= _check("no Saturday bars in ETH", bool((eth["datetime"].dt.dayofweek != 5).all()))

    print(f"\n{'ALL CHECKS PASSED' if ok else 'SOME CHECKS FAILED'}")
    return ok


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
