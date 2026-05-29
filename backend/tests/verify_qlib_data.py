"""Round-trip test: dump OHLCV to Qlib bin format, read it back via D.features.

De-risks the binary encoder before the full backtest loop is built on top of it.

    docker compose run --rm worker python -m backend.tests.verify_qlib_data
"""

import tempfile

import pandas as pd

from backend.services.data_fetcher import IntradayDataFetcher
from backend.services.qlib_data import dump_to_qlib


def _check(label, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' -> ' + detail) if detail else ''}")
    return cond


def main() -> None:
    fetcher = IntradayDataFetcher()
    df = fetcher.get("ES", "15min", "2024-01-08", "2024-01-12", session="RTH")
    print(f"source: {len(df)} bars, {df['datetime'].iloc[0]} .. {df['datetime'].iloc[-1]}")

    provider_uri = tempfile.mkdtemp(prefix="qlibdata_")
    freq = dump_to_qlib(df, "ES", "15min", provider_uri)
    print(f"dumped to {provider_uri}, freq={freq}")

    import qlib
    from qlib.data import D

    qlib.init(provider_uri=provider_uri, region="us",
              expression_cache=None, dataset_cache=None)

    fields = ["$open", "$high", "$low", "$close", "$volume", "$factor", "$change"]
    # Explicit start/end so we read exactly the real bars (the calendar is padded
    # with one trailing boundary timestamp for the backtest stepping).
    import pandas as pd
    start = pd.Timestamp(df["datetime"].iloc[0]).tz_localize(None)
    end = pd.Timestamp(df["datetime"].iloc[-1]).tz_localize(None)
    feats = D.features(["ES"], fields, start_time=start, end_time=end, freq=freq)
    print(feats.head(3).to_string())
    print(f"read back shape={feats.shape}")

    ok = True
    ok &= _check("row count matches", len(feats) == len(df), f"{len(feats)} vs {len(df)}")
    es = feats.loc["ES"] if "ES" in feats.index.get_level_values(0) else feats
    # Compare close prices bar-by-bar (float32 tolerance).
    src_close = df["close"].to_numpy()
    rb_close = es["$close"].to_numpy()
    import numpy as np
    ok &= _check("close prices match", bool(np.allclose(src_close, rb_close, atol=0.01)),
                 f"max diff {np.abs(src_close - rb_close).max():.4f}")
    ok &= _check("factor == 1.0", bool(np.allclose(es["$factor"].to_numpy(), 1.0)))
    ok &= _check("volume matches", bool(np.allclose(df['volume'].to_numpy(), es['$volume'].to_numpy(), atol=1)))
    # Timestamps round-trip (compare naive ET wall-clock).
    src_ts = pd.to_datetime(df["datetime"]).dt.tz_localize(None).to_numpy()
    rb_ts = es.index.get_level_values(-1).to_numpy()
    ok &= _check("timestamps match", bool((src_ts == rb_ts).all()))

    print(f"\n{'ALL OK' if ok else 'FAILED'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
