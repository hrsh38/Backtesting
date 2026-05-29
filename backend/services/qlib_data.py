"""Write an intraday OHLCV DataFrame into Qlib's on-disk binary provider format.

Qlib's Exchange loads its quote panel from a data provider (it cannot ingest a
DataFrame directly), so to use Qlib's SimulatorExecutor we materialize each run's
data as a tiny throwaway Qlib provider directory:

    <provider_uri>/
      calendars/<freq>.txt           # one bar timestamp per line (naive ET)
      instruments/all.txt            # "<SYMBOL>\t<start>\t<end>"
      features/<symbol_lower>/
        open.<freq>.bin  high...  low...  close...  volume...  factor...  change...

Each feature .bin is: float32(start_index) followed by the float32 values
(verified against qlib.data.storage.file_storage.FileFeatureStorage). Our bars are
contiguous from the start of the calendar, so start_index is always 0.

Qlib's Exchange requires $close, $change, $factor, $volume; we also write
open/high/low so strategies can read the full bar.
"""

from pathlib import Path

import numpy as np
import pandas as pd

# Map our resolutions to Qlib freq strings (Qlib expresses hours as minutes).
RESOLUTION_TO_QLIB_FREQ = {
    "1min": "1min",
    "5min": "5min",
    "15min": "15min",
    "30min": "30min",
    "1hour": "60min",
}

RESOLUTION_TO_MINUTES = {"1min": 1, "5min": 5, "15min": 15, "30min": 30, "1hour": 60}

FEATURE_FIELDS = ["open", "high", "low", "close", "volume", "factor", "change"]


def dump_to_qlib(
    df: pd.DataFrame,
    instrument: str,
    resolution: str,
    provider_uri: str | Path,
) -> str:
    """Materialize ``df`` as a Qlib provider dir at ``provider_uri``.

    ``df`` must have columns [datetime, open, high, low, close, volume] with a
    tz-aware ``datetime``. Returns the Qlib freq string to pass to qlib.init /
    D.features / the Exchange.
    """
    if resolution not in RESOLUTION_TO_QLIB_FREQ:
        raise ValueError(f"unknown resolution {resolution!r}")
    if df.empty:
        raise ValueError("cannot dump an empty DataFrame")

    freq = RESOLUTION_TO_QLIB_FREQ[resolution]
    provider_uri = Path(provider_uri)
    symbol = instrument.upper()
    feat_dir = provider_uri / "features" / symbol.lower()
    (provider_uri / "calendars").mkdir(parents=True, exist_ok=True)
    (provider_uri / "instruments").mkdir(parents=True, exist_ok=True)
    feat_dir.mkdir(parents=True, exist_ok=True)

    d = df.copy().sort_values("datetime").reset_index(drop=True)

    # Qlib calendars are naive timestamps; keep ET wall-clock, drop the tz.
    ts = pd.to_datetime(d["datetime"])
    if ts.dt.tz is not None:
        ts = ts.dt.tz_localize(None)
    cal = ts.dt.strftime("%Y-%m-%d %H:%M:%S").tolist()

    # Qlib's backtest reads calendar[last_step + 1] for the final bar's end
    # boundary, so the calendar must extend one bar past the last tradable bar.
    # Features stay at N rows; this trailing timestamp is only a boundary marker.
    trailing = (ts.iloc[-1] + pd.Timedelta(minutes=RESOLUTION_TO_MINUTES[resolution])).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    cal_file = cal + [trailing]

    (provider_uri / "calendars" / f"{freq}.txt").write_text("\n".join(cal_file) + "\n")
    (provider_uri / "instruments" / "all.txt").write_text(
        f"{symbol}\t{cal[0]}\t{trailing}\n"
    )

    # Derived fields required by the Exchange.
    d["factor"] = 1.0
    d["change"] = d["close"].astype("float64").pct_change().fillna(0.0)

    for field in FEATURE_FIELDS:
        values = d[field].to_numpy(dtype="<f4")
        # header float32 = calendar start index (0), then the contiguous values.
        out = np.hstack([np.array([0], dtype="<f4"), values]).astype("<f4")
        out.tofile(feat_dir / f"{field}.{freq}.bin")

    return freq
