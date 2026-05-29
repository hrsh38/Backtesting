"""ORM model for a single backtest run.

Mirrors the ``backtest_runs`` table described in the project spec. ``conversation``
holds the full chat transcript, ``params`` the validated Claude-extracted config,
and ``result`` the Qlib output + computed metrics. ``deleted_at`` backs the soft
delete on ``DELETE /backtests/{id}`` (the spec calls for soft delete, so we keep
the row and stamp a timestamp rather than removing it).
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.db import Base

# Status lifecycle for a run. Kept here as the single source of truth.
RUN_STATUSES = (
    "pending",
    "awaiting_confirmation",
    "running",
    "done",
    "failed",
)


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Claude-generated one-sentence summary shown on the history cards.
    summary: Mapped[str | None] = mapped_column(Text)

    # Full chat transcript: JSON array of {role, content} objects.
    conversation: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )

    # Validated backtest parameters (Claude output). See spec for the schema.
    params: Mapped[dict | None] = mapped_column(JSONB)

    # Celery job tracking.
    job_id: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'pending'")
    )

    # Backtest output: equity_curve, trades, metrics.
    result: Mapped[dict | None] = mapped_column(JSONB)

    error_message: Mapped[str | None] = mapped_column(Text)

    # Links a "refine this strategy" child run back to its parent.
    parent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("backtest_runs.id")
    )

    # Soft-delete marker; NULL means the run is live.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"<BacktestRun id={self.id} status={self.status!r}>"
