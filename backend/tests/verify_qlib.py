"""Smoke test: confirm pyqlib imports, initializes, and the lower-level backtest
classes we need for the intraday runner are importable.

Run inside the worker container:
    docker compose run --rm worker python -m backend.tests.verify_qlib
"""


def main() -> None:
    import os
    import tempfile

    import qlib

    print("qlib version:", qlib.__version__)

    # qlib rejects provider_uri=None (contrary to the spec). We don't use qlib's
    # data provider at all — data is injected via a custom Exchange — so point it
    # at an empty directory just to satisfy initialization.
    provider_uri = os.path.join(tempfile.gettempdir(), "qlib_empty")
    os.makedirs(provider_uri, exist_ok=True)
    qlib.init(
        provider_uri=provider_uri,
        region="us",
        expression_cache=None,
        dataset_cache=None,
    )
    print("qlib.init OK")

    # The lower-level intraday building blocks (NOT the daily workflow pipeline).
    from qlib.backtest.decision import Order, OrderDir, TradeDecisionWO  # noqa: F401
    from qlib.backtest.exchange import Exchange  # noqa: F401
    from qlib.backtest.executor import SimulatorExecutor  # noqa: F401
    from qlib.backtest.position import Position  # noqa: F401
    from qlib.strategy.base import BaseStrategy  # noqa: F401

    # BaseSignalStrategy lives under contrib in 0.9.6 (spec said strategy.base).
    from qlib.contrib.strategy.signal_strategy import BaseSignalStrategy  # noqa: F401

    print("backtest imports OK")
    print("Order dirs:", OrderDir.BUY, OrderDir.SELL)

    # Introspect the Exchange + executor signatures we'll build against.
    import inspect

    print("Exchange.__init__:", str(inspect.signature(Exchange.__init__))[:400])
    print("Order fields:", [f for f in getattr(Order, "__dataclass_fields__", {})])
    print("BaseStrategy.generate_trade_decision:",
          inspect.signature(BaseStrategy.generate_trade_decision))

    import pandas as pd

    print("pandas version:", pd.__version__)
    print("ALL OK")


if __name__ == "__main__":
    main()
