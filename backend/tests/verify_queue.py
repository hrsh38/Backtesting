"""End-to-end async test: enqueue a backtest and let a running worker consume it.

Requires the worker to be running:  docker compose up -d worker
Then:  docker compose run --rm worker python -m backend.tests.verify_queue

Creates a run, enqueues it via the Redis broker (.delay), and polls the DB until
the worker finishes it.
"""

import time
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
    run = BacktestRun(summary="queue test", params=PARAMS, status="pending")
    db.add(run)
    db.commit()
    db.refresh(run)
    rid = str(run.id)
    db.close()

    async_result = run_backtest_task.delay(rid)
    print(f"enqueued run {rid} as celery task {async_result.id}")

    status = None
    err = None
    result = None
    deadline = time.time() + 150
    while time.time() < deadline:
        db = SessionLocal()
        r = db.get(BacktestRun, uuid.UUID(rid))
        status, err, result = r.status, r.error_message, r.result
        db.close()
        if status in ("done", "failed"):
            break
        time.sleep(2)

    print(f"final status: {status} | error: {err}")
    ok = status == "done" and result is not None
    if ok:
        print("metrics:", result["metrics"])
        ok &= result["metrics"]["total_trades"] > 0

    db = SessionLocal()
    r = db.get(BacktestRun, uuid.UUID(rid))
    if r:
        db.delete(r)
        db.commit()
    db.close()

    print("ALL OK" if ok else "FAILED")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
