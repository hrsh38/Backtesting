"""End-to-end Phase 4/6 test: fixed context + chat -> tool-use finalize -> backtest.

Reproduces the scenario that used to loop ("take your best guess ... build it") and
checks the tool-use translator finalizes into a runnable strategy.

    docker compose run --rm worker python -m backend.tests.verify_translator
"""

from backend.services.claude_translator import ClaudeTranslator
from backend.services.data_fetcher import IntradayDataFetcher
from backend.services.qlib_runner import QlibIntradayRunner
from backend.services.strategy_lib import build_target_position

# Use a date range we definitely have data for so we can also run the backtest.
CONTEXT = {
    "instrument": "NQ",
    "resolution": "15min",
    "start_date": "2024-01-02",
    "end_date": "2024-01-31",
    "session": "RTH",
}

VAGUE_MSG = (
    "21 MA strategy: go long when price closes above the 21-period moving average, "
    "exit when it closes back below. Take your best guess for the stop loss and "
    "take profit and just build it."
)


def _check(label, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' -> ' + detail) if detail else ''}")
    return cond


def main() -> None:
    ok = True

    print("== tool-use finalize on a 'best guess' request ==")
    res = ClaudeTranslator().chat([{"role": "user", "content": VAGUE_MSG}], CONTEXT)
    print("ready:", res["ready"])
    print("reply:", res["reply"][:200])
    ok &= _check("finalized in one turn (no loop)", res["ready"] is True)
    if not res["ready"]:
        print("FAILED: still asking instead of finalizing")
        raise SystemExit(1)

    p = res["params"]
    print(f"summary: {res['summary']}")
    print(f"stop_loss_pct={p['stop_loss_pct']} take_profit_pct={p['take_profit_pct']}")
    print("--- generated code ---")
    print(p["strategy"]["code"])
    print("----------------------")

    ok &= _check("context preserved (NQ/15min/RTH)",
                 p["instrument"] == "NQ" and p["resolution"] == "15min" and p["session"] == "RTH")
    ok &= _check("strategy is generated code", p["strategy"]["type"] == "generated")

    print("\n== run it through Qlib ==")
    df = IntradayDataFetcher().get(**CONTEXT)
    target = build_target_position(p, df)
    out = QlibIntradayRunner().run(p, df, target)
    print("metrics:", out["metrics"])
    pnl = sum(t["pnl"] for t in out["trades"])
    ok &= _check("equity ties to PnL",
                 abs(out["equity_curve"][-1][1] - (1_000_000 + pnl)) < max(50.0, abs(pnl) * 0.01),
                 f"equity={out['equity_curve'][-1][1]:.2f}")

    print(f"\n{'ALL OK' if ok else 'FAILED'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
