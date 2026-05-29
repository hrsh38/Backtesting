"""Synchronously exercise the backtest task end-to-end against the DB.

Creates a run row with SMA params, runs the task eagerly (no broker), then reads
the run back and checks status=done with a populated result.

    docker compose run --rm worker python -m backend.tests.verify_dispatch
"""

import uuid

from backend.models.backtest_run import BacktestRun
from backend.models.db import SessionLocal
from backend.services.job_dispatcher import run_backtest_task

PARAMS = {
    "instrument": "ES",
    "resolution": "15min",
    "start_date": "2024-01-02",
    "end_date": "2024-01-31",
    "session": "RTH",
    "strategy": {"type": "sma_crossover", "fast": 10, "slow": 30},
}


def main() -> None:
    db = SessionLocal()
    run = BacktestRun(summary="dispatch test", params=PARAMS, status="pending")
    db.add(run)
    db.commit()
    db.refresh(run)
    rid = str(run.id)
    db.close()
    print("created run", rid)

    # Run eagerly in-process (no broker needed); handles bind=True correctly.
    run_backtest_task.apply(args=[rid])

    db = SessionLocal()
    run = db.get(BacktestRun, uuid.UUID(rid))
    print("status:", run.status, "| error:", run.error_message)
    ok = run.status == "done" and run.result is not None
    if ok:
        m = run.result["metrics"]
        print("metrics:", m)
        print("equity points:", len(run.result["equity_curve"]))
        print("trades:", len(run.result["trades"]))
        ok &= m["total_trades"] > 0 and len(run.result["equity_curve"]) > 0
    db.delete(run)
    db.commit()
    db.close()

    print("ALL OK" if ok else "FAILED")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
