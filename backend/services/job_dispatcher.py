"""Celery task: run a backtest end-to-end and persist the result.

Flow: load the run + params -> fetch data -> build target positions -> Qlib
backtest -> write result + status to the DB. On failure, record the error.

Heavy imports (data fetcher, qlib runner) are done inside the task so importing
this module stays cheap; the worker imports it at startup to register the task.
"""

import logging
import uuid

from backend.celery_app import celery_app
from backend.models.backtest_run import BacktestRun
from backend.models.db import SessionLocal

logger = logging.getLogger(__name__)


@celery_app.task(name="run_backtest", bind=True)
def run_backtest_task(self, run_id: str) -> dict:
    from backend.services.data_fetcher import IntradayDataFetcher
    from backend.services.qlib_runner import QlibIntradayRunner
    from backend.services.strategy_lib import build_target_position

    rid = uuid.UUID(str(run_id))
    db = SessionLocal()
    try:
        run = db.get(BacktestRun, rid)
        if run is None:
            logger.error("run %s not found", run_id)
            return {"status": "not_found"}

        run.status = "running"
        run.job_id = getattr(self.request, "id", None)
        db.commit()

        params = run.params or {}
        logger.info("running backtest %s: %s", run_id, params.get("instrument"))

        df = IntradayDataFetcher().get(
            instrument=params["instrument"],
            resolution=params["resolution"],
            start_date=params["start_date"],
            end_date=params["end_date"],
            session=params.get("session", "RTH"),
        )
        target = build_target_position(params, df)
        result = QlibIntradayRunner().run(params, df, target)

        run.result = result
        run.status = "done"
        db.commit()
        logger.info("backtest %s done: %s trades", run_id, result["metrics"]["total_trades"])
        return {"status": "done"}

    except Exception as exc:  # noqa: BLE001 - record and re-raise
        logger.exception("backtest %s failed", run_id)
        db.rollback()
        run = db.get(BacktestRun, rid)
        if run is not None:
            run.status = "failed"
            run.error_message = f"{type(exc).__name__}: {exc}"[:2000]
            db.commit()
        raise
    finally:
        db.close()
