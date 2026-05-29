"""Verify stop-loss/take-profit enforcement on the target series.

Runs the built-in SMA crossover with and without a stop loss and checks that the
stop changes the trades, fires real exits, and preserves the equity<->PnL tie.

    docker compose run --rm worker python -m backend.tests.verify_stops
"""

from backend.services.data_fetcher import IntradayDataFetcher
from backend.services.qlib_runner import QlibIntradayRunner
from backend.services.strategy_lib import build_target_position

BASE_PARAMS = {
    "instrument": "ES",
    "resolution": "15min",
    "start_date": "2024-01-02",
    "end_date": "2024-01-31",
    "session": "RTH",
    "strategy": {"type": "sma_crossover", "fast": 10, "slow": 30},
}


def _check(label, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' -> ' + detail) if detail else ''}")
    return cond


def run_case(df, params):
    target = build_target_position(params, df)
    res = QlibIntradayRunner().run(params, df, target)
    pnl = sum(t["pnl"] for t in res["trades"])
    return res, pnl


def main() -> None:
    ok = True
    df = IntradayDataFetcher().get("ES", "15min", "2024-01-02", "2024-01-31", "RTH")

    print("== no stop ==")
    base_res, base_pnl = run_case(df, {**BASE_PARAMS})
    print(f"  trades={len(base_res['trades'])}, total_return={base_res['metrics']['total_return_pct']}%")

    print("== 0.3% stop loss ==")
    stop_params = {**BASE_PARAMS, "stop_loss_pct": 0.3}
    stop_res, stop_pnl = run_case(df, stop_params)
    print(f"  trades={len(stop_res['trades'])}, total_return={stop_res['metrics']['total_return_pct']}%")

    ok &= _check(
        "stop changes the trade set",
        len(stop_res["trades"]) != len(base_res["trades"])
        or stop_res["metrics"]["total_return_pct"] != base_res["metrics"]["total_return_pct"],
    )

    # At least one trade should be a stop exit (loss at/below ~ -0.3% of entry).
    stop_exits = [
        t for t in stop_res["trades"]
        if (t["exit_price"] - t["entry_price"]) / t["entry_price"] <= -0.0025
    ]
    ok &= _check("at least one stop-loss exit fired", len(stop_exits) > 0, f"{len(stop_exits)} stop exits")

    # Equity<->PnL invariant preserved with stops.
    for label, res, pnl in [("no-stop", base_res, base_pnl), ("stop", stop_res, stop_pnl)]:
        end = res["equity_curve"][-1][1]
        ok &= _check(
            f"{label}: qlib equity ties to PnL",
            abs(end - (1_000_000 + pnl)) < max(50.0, abs(pnl) * 0.01),
            f"equity={end:.2f}, 1M+pnl={1_000_000 + pnl:.2f}",
        )

    print(f"\n{'ALL OK' if ok else 'FAILED'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
