"""Backtest CRUD + execute endpoints.

CRUD (create / list / detail / status / soft-delete) is wired to the database
and fully functional in Phase 1. The ``/run`` endpoint is a STUB: it flips the
run to ``running`` and returns a placeholder job id. The real Celery dispatch
(fetch data -> Qlib runner -> write result) lands in Phase 3.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.backtest_run import BacktestRun
from backend.models.db import get_db
from backend.schemas.backtest import (
    MetricsPreview,
    RunCreateRequest,
    RunCreateResponse,
    RunDetail,
    RunExecuteResponse,
    RunListItem,
    RunStatusResponse,
)
from backend.security import get_current_user

router = APIRouter(prefix="/backtests", tags=["backtests"])


def _get_run_or_404(db: Session, run_id: uuid.UUID) -> BacktestRun:
    run = db.get(BacktestRun, run_id)
    if run is None or run.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return run


def _to_list_item(run: BacktestRun) -> RunListItem:
    metrics_preview = None
    if run.result and isinstance(run.result.get("metrics"), dict):
        m = run.result["metrics"]
        metrics_preview = MetricsPreview(
            total_return_pct=m.get("total_return_pct"),
            sharpe_ratio=m.get("sharpe_ratio"),
            win_rate_pct=m.get("win_rate_pct"),
        )
    return RunListItem(
        id=run.id,
        summary=run.summary,
        status=run.status,
        created_at=run.created_at,
        params=run.params,
        metrics_preview=metrics_preview,
    )


@router.post("", response_model=RunCreateResponse, status_code=status.HTTP_201_CREATED)
def create_run(
    body: RunCreateRequest | None = None,
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> RunCreateResponse:
    """Create an empty run record. The conversation is built up via /chat.

    An optional ``parent_run_id`` links a "refine this strategy" child to its
    parent (the new run still gathers its own params via chat).
    """
    parent_id = body.parent_run_id if body else None
    if parent_id is not None:
        parent = db.get(BacktestRun, parent_id)
        if parent is None or parent.deleted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Parent run not found"
            )

    run = BacktestRun(parent_run_id=parent_id)
    db.add(run)
    db.commit()
    db.refresh(run)
    return RunCreateResponse(id=run.id)


@router.get("", response_model=list[RunListItem])
def list_runs(
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> list[RunListItem]:
    stmt = (
        select(BacktestRun)
        .where(BacktestRun.deleted_at.is_(None))
        .order_by(BacktestRun.created_at.desc())
    )
    runs = db.scalars(stmt).all()
    return [_to_list_item(r) for r in runs]


@router.get("/{run_id}", response_model=RunDetail)
def get_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> BacktestRun:
    return _get_run_or_404(db, run_id)


@router.get("/{run_id}/status", response_model=RunStatusResponse)
def get_run_status(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> BacktestRun:
    """Lightweight endpoint for the frontend polling hook."""
    return _get_run_or_404(db, run_id)


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> None:
    """Soft delete: stamp deleted_at, keep the row."""
    run = _get_run_or_404(db, run_id)
    run.deleted_at = datetime.now(timezone.utc)
    db.commit()


@router.post("/{run_id}/run", response_model=RunExecuteResponse)
def run_backtest(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> RunExecuteResponse:
    """Dispatch the backtest to the Celery worker.

    Enqueues by task name (no qlib import on the API side) and records the
    Celery task id as job_id. The worker fetches data, runs Qlib, and writes the
    result; the frontend polls GET /{id}/status.
    """
    run = _get_run_or_404(db, run_id)
    if not run.params:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run has no params yet; complete the chat first.",
        )

    # Imported here so a Celery/Redis hiccup can't break the rest of the router.
    from backend.celery_app import celery_app

    task = celery_app.send_task("run_backtest", args=[str(run_id)])
    run.job_id = task.id
    run.status = "running"
    db.commit()
    db.refresh(run)
    return RunExecuteResponse(job_id=run.job_id, status=run.status)
