"""Databento -> Parquet intraday OHLCV fetcher.

Fetches NQ/ES intraday bars from Databento's CME Globex dataset, resamples to the
requested resolution, filters to the requested session (RTH/ETH), and caches the
result as Parquet on disk. All downstream code (Qlib runner) consumes the clean
DataFrame this returns; it never talks to Databento directly.

Returned DataFrame columns (one row per bar):
    datetime  -- tz-aware (America/New_York), the bar's OPEN time
    open, high, low, close  -- float prices
    volume    -- int

Design notes / v1 limitations:
- Databento OHLCV bars are timestamped at the bar's open (interval start). We
  resample with label/closed='left' to preserve that convention.
- Sub-hour resolutions (5/15/30 min) are resampled from ohlcv-1m; 1hour uses
  native ohlcv-1h (per spec, for cost). Native hourly bars sit on exchange
  clock-hour boundaries, so the 09:00 ET hourly bar is dropped by the RTH filter
  (its open is before 09:30) -- RTH hourly therefore starts at 10:00. Sub-hour
  resolutions align cleanly to 09:30. This is acceptable for v1.
- A run's calendar date range is interpreted in ET: we keep bars whose ET
  *calendar date* is within [start_date, end_date] and that pass the session
  rule. ETH bars belonging to a session that opened the prior evening keep that
  prior evening's ET date.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Minutes-of-day boundaries (ET).
_RTH_OPEN = 9 * 60 + 30   # 09:30
_RTH_CLOSE = 16 * 60      # 16:00
_BREAK_START = 17 * 60    # 17:00 daily maintenance break
_BREAK_END = 18 * 60      # 18:00 session (re)open

OHLCV_COLUMNS = ["datetime", "open", "high", "low", "close", "volume"]


class IntradayDataFetcher:
    DATASET = "GLBX.MDP3"  # CME Globex MDP 3.0
    SYMBOLS = {"ES": "ES.c.0", "NQ": "NQ.c.0"}  # continuous front-month
    # Raw Databento schema fetched for each target resolution.
    SCHEMA_MAP = {
        "1min": "ohlcv-1m",
        "5min": "ohlcv-1m",
        "15min": "ohlcv-1m",
        "30min": "ohlcv-1m",
        "1hour": "ohlcv-1h",
    }
    # pandas resample rule for each target resolution (None = no resample needed).
    RESAMPLE_RULE = {
        "1min": None,
        "5min": "5min",
        "15min": "15min",
        "30min": "30min",
        "1hour": None,
    }
    TZ = "America/New_York"
    MAX_DAYS = 730  # cap any single request at ~2 years (cost control)

    def __init__(self, api_key: str | None = None, cache_dir: str | Path | None = None):
        settings = get_settings()
        self.api_key = api_key or settings.databento_api_key
        self.cache_dir = Path(cache_dir or settings.data_cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    # --- public API ---------------------------------------------------------

    def get(
        self,
        instrument: str,
        resolution: str,
        start_date: str,
        end_date: str,
        session: str = "RTH",
    ) -> pd.DataFrame:
        instrument = instrument.upper()
        session = session.upper()
        self._validate(instrument, resolution, session)

        sd = pd.Timestamp(start_date).date()
        ed = pd.Timestamp(end_date).date()
        if ed < sd:
            raise ValueError(f"end_date {ed} is before start_date {sd}")
        if (ed - sd).days > self.MAX_DAYS:
            raise ValueError(
                f"date range {(ed - sd).days}d exceeds {self.MAX_DAYS}d cap; split it"
            )

        cache_path = self._cache_path(instrument, resolution, session, sd, ed)
        if cache_path.exists():
            logger.info("cache hit: %s", cache_path.name)
            return pd.read_parquet(cache_path)

        logger.info(
            "cache miss: fetching %s %s %s %s..%s", instrument, resolution, session, sd, ed
        )
        raw = self._fetch_raw(instrument, resolution, sd, ed)
        df = self._resample(raw, resolution)
        df = self._filter_session(df, session)
        df = self._filter_date_range(df, sd, ed)
        df = self._finalize(df)

        df.to_parquet(cache_path, index=False)
        logger.info("cached %d bars -> %s", len(df), cache_path.name)
        return df

    # --- internals ----------------------------------------------------------

    def _validate(self, instrument: str, resolution: str, session: str) -> None:
        if instrument not in self.SYMBOLS:
            raise ValueError(f"unknown instrument {instrument!r}; expected ES or NQ")
        if resolution not in self.SCHEMA_MAP:
            raise ValueError(
                f"unknown resolution {resolution!r}; expected one of "
                f"{list(self.SCHEMA_MAP)}"
            )
        if session not in ("RTH", "ETH"):
            raise ValueError(f"unknown session {session!r}; expected RTH or ETH")
        if not self.api_key:
            raise RuntimeError("DATABENTO_API_KEY is not set")

    def _cache_path(self, instrument, resolution, session, sd, ed) -> Path:
        return self.cache_dir / f"{instrument}_{resolution}_{session}_{sd}_{ed}.parquet"

    def _fetch_raw(self, instrument, resolution, sd, ed) -> pd.DataFrame:
        """Fetch raw 1m or 1h bars from Databento as an ET-indexed OHLCV frame."""
        import databento as db

        client = db.Historical(key=self.api_key)
        schema = self.SCHEMA_MAP[resolution]
        symbol = self.SYMBOLS[instrument]

        # ET dates -> UTC fetch window. Over-fetch the tail by 2 days so bars whose
        # ET date is end_date but whose UTC timestamp spills past UTC-midnight are
        # captured; the ET date filter trims the surplus afterwards.
        start = pd.Timestamp(sd, tz="UTC")
        end = pd.Timestamp(ed, tz="UTC") + pd.Timedelta(days=2)

        try:
            cost = client.metadata.get_cost(
                dataset=self.DATASET,
                symbols=[symbol],
                schema=schema,
                start=start,
                end=end,
                stype_in="continuous",
            )
            logger.info(
                "Databento est. cost $%.4f (%s %s %s..%s)", cost, symbol, schema, sd, ed
            )
        except Exception as exc:  # cost estimate is best-effort; never block a fetch
            logger.warning("Databento cost estimate failed: %s", exc)

        store = client.timeseries.get_range(
            dataset=self.DATASET,
            symbols=[symbol],
            schema=schema,
            start=start,
            end=end,
            stype_in="continuous",
        )
        df = store.to_df()  # tz-aware UTC index (ts_event), float prices by default
        if df.empty:
            return df

        df = df[["open", "high", "low", "close", "volume"]].copy()
        # Safety net: if prices came back as fixed-point integers (1e-9), rescale.
        if df["close"].median() > 1e6:
            df[["open", "high", "low", "close"]] /= 1e9
        df.index = df.index.tz_convert(self.TZ)
        df.index.name = "datetime"
        return df

    def _resample(self, df: pd.DataFrame, resolution: str) -> pd.DataFrame:
        rule = self.RESAMPLE_RULE[resolution]
        if df.empty or rule is None:
            return df
        agg = (
            df.resample(rule, label="left", closed="left")
            .agg(
                {
                    "open": "first",
                    "high": "max",
                    "low": "min",
                    "close": "last",
                    "volume": "sum",
                }
            )
            .dropna(subset=["open"])  # drop empty bins (no trades in interval)
        )
        return agg

    def _filter_session(self, df: pd.DataFrame, session: str) -> pd.DataFrame:
        if df.empty:
            return df
        idx = df.index
        mod = idx.hour.to_numpy() * 60 + idx.minute.to_numpy()
        wd = idx.dayofweek.to_numpy()  # Mon=0 .. Sun=6

        if session == "RTH":
            keep = (mod >= _RTH_OPEN) & (mod < _RTH_CLOSE) & (wd <= 4)
        else:  # ETH: Sun 18:00 ET -> Fri 17:00 ET, daily 17:00-18:00 break
            keep = np.ones(len(idx), dtype=bool)
            keep &= wd != 5  # no Saturday
            keep &= ~((wd == 6) & (mod < _BREAK_END))  # Sunday only from 18:00
            keep &= ~((wd == 4) & (mod >= _BREAK_START))  # Friday closes at 17:00
            keep &= ~((wd <= 3) & (mod >= _BREAK_START) & (mod < _BREAK_END))  # break
        return df[keep]

    def _filter_date_range(self, df: pd.DataFrame, sd, ed) -> pd.DataFrame:
        if df.empty:
            return df
        dates = df.index.date
        return df[(dates >= sd) & (dates <= ed)]

    def _finalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=OHLCV_COLUMNS)
        out = df.reset_index()
        out["volume"] = out["volume"].astype("int64")
        return out[OHLCV_COLUMNS]
