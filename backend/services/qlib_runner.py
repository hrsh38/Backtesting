"""Qlib intraday backtest runner.

Runs a backtest through Qlib's lower-level ``backtest()`` / ``SimulatorExecutor``
pipeline (NOT the daily workflow). The flow:

  1. Scale prices by the contract multiplier (Qlib accounts value as price*amount,
     like a stock; scaling makes 1 unit == 1 futures contract and the account
     value come out in real dollars: ES = $50/pt, NQ = $20/pt).
  2. Dump the scaled OHLCV into a throwaway Qlib binary provider dir.
  3. qlib.init() at that dir.
  4. Build a TargetPositionStrategy (holds N contracts per bar per a target series)
     + SimulatorExecutor + Exchange (no costs in v1, deal at bar close).
  5. backtest() -> portfolio metrics; the 'account' series is the equity curve.
  6. Reconstruct the round-trip trade log from the target-position transitions.
  7. compute_metrics().

NOTE on process state: qlib uses global state (qlib.init sets a process-wide
config + data cache). The Celery worker runs with worker_max_tasks_per_child=1 so
every backtest gets a fresh process and clean qlib state.
"""

from __future__ import annotations

import copy
import logging
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from backend.services.qlib_data import RESOLUTION_TO_QLIB_FREQ, dump_to_qlib

logger = logging.getLogger(__name__)


def _naive(ts) -> pd.Timestamp:
    """Normalize a timestamp to tz-naive (Qlib calendars are tz-naive)."""
    ts = pd.Timestamp(ts)
    return ts.tz_localize(None) if ts.tz is not None else ts


CONTRACT_MULTIPLIER = {"ES": 50.0, "NQ": 20.0}
INITIAL_CASH = 1_000_000.0

# Approx tradable bars per year, for annualizing Sharpe / returns (RTH-based,
# per the project spec).
TRADING_BARS_PER_YEAR = {
    "1min": 97500,
    "5min": 19500,
    "15min": 6500,
    "30min": 3250,
    "1hour": 1625,
}


# --- Strategy ---------------------------------------------------------------
# Imported at module load: only the worker imports this module, and it needs qlib.
from qlib.backtest.decision import Order, OrderDir, TradeDecisionWO  # noqa: E402
from qlib.strategy.base import BaseStrategy  # noqa: E402


class TargetPositionStrategy(BaseStrategy):
    """Holds a target number of contracts each bar, per a precomputed series.

    ``target_by_time`` maps a bar's (naive) open timestamp -> contracts to hold
    entering that bar. Each step it emits a single Order to close the gap between
    the current holding and the target. Long-only in v1 (targets are >= 0).
    """

    def __init__(self, stock_id: str, target_by_time: dict, **kwargs):
        super().__init__(**kwargs)
        self.stock_id = stock_id
        self.target_by_time = target_by_time

    def generate_trade_decision(self, execute_result=None):
        step = self.trade_calendar.get_trade_step()
        start, end = self.trade_calendar.get_step_time(step)
        target = float(self.target_by_time.get(_naive(start), 0.0))

        position = copy.deepcopy(self.trade_position)
        current = position.get_stock_amount(self.stock_id)
        delta = target - current

        orders = []
        if abs(delta) > 1e-9 and self.trade_exchange.is_stock_tradable(
            stock_id=self.stock_id, start_time=start, end_time=end
        ):
            order = Order(
                stock_id=self.stock_id,
                amount=abs(delta),
                direction=OrderDir.BUY if delta > 0 else OrderDir.SELL,
                start_time=start,
                end_time=end,
            )
            orders.append(order)
        return TradeDecisionWO(orders, self)


# --- Runner -----------------------------------------------------------------


class QlibIntradayRunner:
    def run(
        self,
        params: dict,
        ohlcv_df: pd.DataFrame,
        target_position: pd.Series,
    ) -> dict:
        """Run a backtest. ``target_position`` is contracts-to-hold per bar,
        indexed by the bar's tz-aware datetime (same index as ohlcv_df)."""
        instrument = params["instrument"].upper()
        resolution = params["resolution"]
        multiplier = CONTRACT_MULTIPLIER[instrument]

        df = ohlcv_df.copy().sort_values("datetime").reset_index(drop=True)

        # Scale prices so Qlib's stock-style accounting yields futures dollars.
        scaled = df.copy()
        for col in ["open", "high", "low", "close"]:
            scaled[col] = scaled[col] * multiplier

        provider_uri = tempfile.mkdtemp(prefix="qlibrun_")
        freq = dump_to_qlib(scaled, instrument, resolution, provider_uri)

        import qlib

        qlib.init(
            provider_uri=provider_uri,
            region="us",
            expression_cache=None,
            dataset_cache=None,
        )

        from qlib.backtest import backtest as run_backtest
        from qlib.backtest.executor import SimulatorExecutor

        # Naive ET timestamps (Qlib calendars are tz-naive).
        ts = pd.to_datetime(df["datetime"])
        if ts.dt.tz is not None:
            ts = ts.dt.tz_localize(None)
        start_time, end_time = ts.iloc[0], ts.iloc[-1]

        # Disable the benchmark: qlib defaults to loading CSI300 (and at 1min freq),
        # which our data dir doesn't have. Passing a pd.Series benchmark makes qlib
        # use it directly instead of loading one. Zero => "no benchmark return".
        bench = pd.Series(0.0, index=pd.DatetimeIndex(ts.values))

        target_by_time = {_naive(t): float(v) for t, v in target_position.items()}
        strategy = TargetPositionStrategy(stock_id=instrument, target_by_time=target_by_time)

        executor = SimulatorExecutor(
            time_per_step=freq,
            generate_portfolio_metrics=True,
            verbose=False,
            trade_type="serial",
        )

        exchange_kwargs = {
            "freq": freq,
            "codes": [instrument],
            "deal_price": "close",
            "open_cost": 0.0,
            "close_cost": 0.0,
            "min_cost": 0.0,
            "trade_unit": None,  # allow whole-contract amounts without rounding
            "limit_threshold": None,
        }

        portfolio_dict, _indicator_dict = run_backtest(
            start_time=start_time,
            end_time=end_time,
            strategy=strategy,
            executor=executor,
            benchmark=bench,
            account=INITIAL_CASH,
            exchange_kwargs=exchange_kwargs,
        )

        equity = self._extract_equity_curve(portfolio_dict)
        trades = self._reconstruct_trades(df, target_position, multiplier, resolution)
        metrics = compute_metrics(equity, trades, resolution)

        return {
            "equity_curve": [[t.isoformat(), float(v)] for t, v in equity.items()],
            "trades": trades,
            "metrics": metrics,
        }

    def _extract_equity_curve(self, portfolio_dict: dict) -> pd.Series:
        key = next(iter(portfolio_dict))
        val = portfolio_dict[key]
        report_df = val[0] if isinstance(val, (tuple, list)) else val
        logger.info("portfolio report columns: %s", list(report_df.columns))
        col = "account" if "account" in report_df.columns else report_df.columns[0]
        equity = report_df[col].astype(float)
        equity.index = pd.to_datetime(equity.index)
        return equity

    def _reconstruct_trades(self, df, target_position, multiplier, resolution) -> list:
        # Look up targets by naive-ET key, matching how the strategy keys them.
        tgt_lookup = {_naive(t): float(v) for t, v in target_position.items()}

        trades = []
        pos = 0.0
        entry_time = None
        entry_price = None
        for t, price in zip(df["datetime"], df["close"].astype(float)):
            tgt = tgt_lookup.get(_naive(t), 0.0)
            if pos == 0.0 and tgt > 0.0:
                pos, entry_time, entry_price = tgt, t, price
            elif pos > 0.0 and tgt == 0.0:
                trades.append(self._make_trade(entry_time, t, entry_price, price, pos, multiplier))
                pos = 0.0
        if pos > 0.0:  # close any open position at the last bar
            last_t = df["datetime"].iloc[-1]
            last_price = float(df["close"].iloc[-1])
            trades.append(
                self._make_trade(entry_time, last_t, entry_price, last_price, pos, multiplier)
            )
        return trades

    @staticmethod
    def _make_trade(entry_time, exit_time, entry_price, exit_price, contracts, multiplier) -> dict:
        pnl = (exit_price - entry_price) * multiplier * contracts
        duration_min = (pd.Timestamp(exit_time) - pd.Timestamp(entry_time)).total_seconds() / 60.0
        return {
            "entry_time": pd.Timestamp(entry_time).isoformat(),
            "exit_time": pd.Timestamp(exit_time).isoformat(),
            "direction": "long",
            "entry_price": round(entry_price, 2),
            "exit_price": round(exit_price, 2),
            "contracts": contracts,
            "pnl": round(pnl, 2),
            "duration_min": round(duration_min, 1),
        }


def compute_metrics(equity: pd.Series, trades: list, resolution: str) -> dict:
    equity = equity.astype(float)
    returns = equity.pct_change().dropna()
    bars_per_year = TRADING_BARS_PER_YEAR[resolution]

    start_val, end_val = float(equity.iloc[0]), float(equity.iloc[-1])
    total_return = end_val / start_val - 1.0 if start_val else 0.0
    years = len(equity) / bars_per_year if bars_per_year else 0.0
    ann_return = (end_val / start_val) ** (1.0 / years) - 1.0 if years > 0 and start_val > 0 else 0.0

    std = returns.std()
    sharpe = (returns.mean() / std) * (bars_per_year ** 0.5) if std and std > 0 else 0.0
    max_dd = float(((equity / equity.cummax()) - 1.0).min()) if len(equity) else 0.0

    wins = [t for t in trades if t["pnl"] > 0]
    win_rate = len(wins) / len(trades) if trades else 0.0
    gross_profit = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in trades if t["pnl"] < 0))
    profit_factor = gross_profit / gross_loss if gross_loss else None
    avg_dur = float(np.mean([t["duration_min"] for t in trades])) if trades else 0.0

    return {
        "total_return_pct": round(total_return * 100, 2),
        "annualized_return_pct": round(ann_return * 100, 2),
        "sharpe_ratio": round(float(sharpe), 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "win_rate_pct": round(win_rate * 100, 1),
        "profit_factor": round(profit_factor, 2) if profit_factor is not None else None,
        "total_trades": len(trades),
        "avg_trade_duration_min": round(avg_dur, 1),
    }
