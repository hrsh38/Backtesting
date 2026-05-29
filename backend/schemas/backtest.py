"""Backtest request/response schemas.

These mirror the JSONB shapes stored on ``backtest_runs``. ``params`` and
``result`` are deliberately permissive (``dict``) at the API boundary for now —
the strict ``BacktestParams`` model documents the expected shape and is used to
validate Claude output starting in Phase 4.
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Instrument = Literal["ES", "NQ"]
Resolution = Literal["1min", "5min", "15min", "30min", "1hour"]
Session = Literal["RTH", "ETH"]
RunStatus = Literal["pending", "awaiting_confirmation", "running", "done", "failed"]


class Indicator(BaseModel):
    name: str
    period: int | None = None
    params: dict[str, Any] | None = None


class BacktestParams(BaseModel):
    """Validated strategy parameters extracted by Claude (Phase 4)."""

    instrument: Instrument
    resolution: Resolution
    start_date: str
    end_date: str
    session: Session
    indicators: list[Indicator] = Field(default_factory=list)
    entry_logic: str
    exit_logic: str
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None
    position_size: str = "1_contract"
    direction: str | None = None
    strategy_code: str | None = None


# --- API I/O ----------------------------------------------------------------


class RunCreateRequest(BaseModel):
    # Optional: links a "refine this strategy" child run to its parent.
    parent_run_id: UUID | None = None


class RunCreateResponse(BaseModel):
    id: UUID


class MetricsPreview(BaseModel):
    """Subset of metrics shown inline on history cards."""

    total_return_pct: float | None = None
    sharpe_ratio: float | None = None
    win_rate_pct: float | None = None


class RunListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    summary: str | None = None
    status: RunStatus
    created_at: datetime
    params: dict[str, Any] | None = None
    metrics_preview: MetricsPreview | None = None


class RunDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
    summary: str | None = None
    conversation: list[dict[str, Any]]
    params: dict[str, Any] | None = None
    job_id: str | None = None
    status: RunStatus
    result: dict[str, Any] | None = None
    error_message: str | None = None
    parent_run_id: UUID | None = None


class RunStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: RunStatus
    result: dict[str, Any] | None = None
    error_message: str | None = None


class RunExecuteResponse(BaseModel):
    job_id: str
    status: RunStatus
