"""Verify the Phase 6 backend additions: rate limiter + parent_run_id linking.

    docker compose run --rm worker python -m backend.tests.verify_polish
"""

import uuid

from fastapi import HTTPException

from backend.models.backtest_run import BacktestRun
from backend.models.db import SessionLocal
from backend.ratelimit import SlidingWindowLimiter


def _check(label, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' -> ' + detail) if detail else ''}")
    return cond


def main() -> None:
    ok = True

    print("== rate limiter ==")
    lim = SlidingWindowLimiter(max_calls=2, window_secs=60)
    lim.check("k")
    lim.check("k")
    try:
        lim.check("k")
        ok &= _check("3rd call within window blocked", False)
    except HTTPException as e:
        ok &= _check("3rd call blocked with 429", e.status_code == 429, str(e.detail))

    print("== parent_run_id linking ==")
    db = SessionLocal()
    from sqlalchemy import select

    # Purge any leftover test rows (children first to respect the self-FK).
    leftovers = db.scalars(
        select(BacktestRun).where(
            BacktestRun.summary.in_(["__parent__", "__child__", "parent", "child"])
        )
    ).all()
    for r in sorted(leftovers, key=lambda x: x.parent_run_id is None):
        db.delete(r)
        db.commit()

    parent = BacktestRun(summary="__parent__")
    db.add(parent)
    db.commit()
    db.refresh(parent)
    child = BacktestRun(summary="__child__", parent_run_id=parent.id)
    db.add(child)
    db.commit()
    db.refresh(child)
    ok &= _check("child links to parent", child.parent_run_id == parent.id,
                 f"{child.parent_run_id}")

    # cleanup: child first, then parent (separate commits avoid a batched delete
    # that would violate the self-referential FK).
    db.delete(child)
    db.commit()
    db.delete(parent)
    db.commit()
    db.close()

    print(f"\n{'ALL OK' if ok else 'FAILED'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
