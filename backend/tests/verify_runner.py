"""Direct end-to-end test of QlibIntradayRunner with an SMA-crossover strategy.

Runs the full Qlib backtest loop (no Celery yet) on one month of ES 15-min RTH
data and prints the equity curve summary, trade log, and metrics.

    docker compose run --rm worker python -m backend.tests.verify_runner
"""

import pandas as pd

from backend.services.data_fetcher import IntradayDataFetcher
from backend.services.qlib_runner import QlibIntradayRunner


def sma_crossover_target(df: pd.DataFrame, fast: int, slow: int) -> pd.Series:
    """Long 1 contract when fast SMA > slow SMA, else flat. Signal is lagged one
    bar (decide on bar t-1's close, hold during bar t) to avoid lookahead."""
    close = df["close"]
    fast_ma = close.rolling(fast).mean()
    slow_ma = close.rolling(slow).mean()
    signal = (fast_ma > slow_ma).astype(float)
    target = signal.shift(1).fillna(0.0)
    return pd.Series(target.values, index=df["datetime"].values)


def _check(label, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' -> ' + detail) if detail else ''}")
    return cond


def main() -> None:
    params = {"instrument": "ES", "resolution": "15min"}
    df = IntradayDataFetcher().get("ES", "15min", "2024-01-02", "2024-01-31", session="RTH")
    print(f"data: {len(df)} bars, {df['datetime'].iloc[0]} .. {df['datetime'].iloc[-1]}")

    target = sma_crossover_target(df, fast=10, slow=30)
    print(f"bars long: {int((target > 0).sum())} / {len(target)}")

    result = QlibIntradayRunner().run(params, df, target)

    eq = result["equity_curve"]
    trades = result["trades"]
    metrics = result["metrics"]

    print(f"\nequity curve points: {len(eq)}")
    print(f"  start: {eq[0]}")
    print(f"  end:   {eq[-1]}")
    print(f"\ntrades: {len(trades)}")
    for t in trades[:5]:
        print("  ", t)
    print("\nmetrics:")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    ok = True
    ok &= _check("equity curve non-empty", len(eq) == len(df), f"{len(eq)} vs {len(df)}")
    ok &= _check("equity starts at $1,000,000", abs(eq[0][1] - 1_000_000) < 1.0, f"{eq[0][1]}")
    ok &= _check("at least one trade", len(trades) > 0, f"{len(trades)}")
    # Cross-check: equity end ~= initial + sum(trade pnl) (zero costs in v1).
    pnl_sum = sum(t["pnl"] for t in trades)
    expected_end = 1_000_000 + pnl_sum
    ok &= _check(
        "qlib equity end matches sum of trade PnL",
        abs(eq[-1][1] - expected_end) < max(50.0, abs(pnl_sum) * 0.01),
        f"qlib={eq[-1][1]:.2f} vs reconstructed={expected_end:.2f} (pnl_sum={pnl_sum:.2f})",
    )
    ok &= _check("total_trades metric matches", metrics["total_trades"] == len(trades))

    print(f"\n{'ALL OK' if ok else 'FAILED'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
