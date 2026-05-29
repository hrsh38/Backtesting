"""Translate strategy params into a per-bar target-position series.

For Phase 3 this supports a small set of built-in strategy specs (driven by
``params["strategy"]``). In Phase 4 this is where Claude-generated strategy logic
will plug in (producing the same target-position series the runner consumes), so
the LLM never has to touch Qlib's finicky Order API directly.

A target-position series maps each bar's datetime -> number of contracts to hold
entering that bar (long-only, >= 0, in v1).
"""

import ast

import numpy as np
import pandas as pd


def build_target_position(params: dict, df: pd.DataFrame) -> pd.Series:
    spec = params.get("strategy") or {}
    stype = spec.get("type", "sma_crossover")

    if stype == "sma_crossover":
        base = _sma_crossover(df, int(spec.get("fast", 10)), int(spec.get("slow", 30)),
                              float(spec.get("contracts", 1)))
    elif stype == "generated":
        base = _run_generated(spec.get("code", ""), df)
    else:
        raise ValueError(
            f"unknown strategy type {stype!r} (supported: sma_crossover, generated)"
        )

    return _apply_stops(base, df, params.get("stop_loss_pct"), params.get("take_profit_pct"))


def _apply_stops(target: pd.Series, df: pd.DataFrame, stop_loss_pct, take_profit_pct) -> pd.Series:
    """Force an exit when a held position's loss/gain crosses the stop / take-profit
    threshold, evaluated at bar close (no intrabar fills — consistent with Qlib's
    close-price execution). Checks use the PRIOR bar's close so there's no
    look-ahead. After a stop/TP exit, stay flat until the base signal goes flat
    again (so we don't immediately re-enter inside the same signal window).
    """
    sl = float(stop_loss_pct) if stop_loss_pct else 0.0
    tp = float(take_profit_pct) if take_profit_pct else 0.0
    if sl <= 0 and tp <= 0:
        return target

    base = np.asarray(target.values, dtype="float64")
    closes = df["close"].astype("float64").to_numpy()
    n = len(base)
    eff = np.zeros(n, dtype="float64")

    pos = 0.0
    entry_price = None
    blocked = False  # stopped/TP'd out; wait for the signal to reset to flat
    for i in range(n):
        sig = base[i]
        if sig == 0.0:
            blocked = False

        # Risk check on the prior bar's close (no look-ahead) while holding.
        if pos > 0.0 and entry_price is not None and i > 0:
            prev = closes[i - 1]
            hit_sl = sl > 0 and prev <= entry_price * (1 - sl / 100.0)
            hit_tp = tp > 0 and prev >= entry_price * (1 + tp / 100.0)
            if hit_sl or hit_tp:
                pos = 0.0
                entry_price = None
                blocked = True

        if pos == 0.0:
            if sig > 0.0 and not blocked:
                pos = sig
                entry_price = closes[i]  # filled at this bar's close
        elif sig == 0.0:
            pos = 0.0
            entry_price = None
        else:
            pos = sig  # follow the signal's sizing while held

        eff[i] = pos

    return pd.Series(eff, index=df["datetime"].values)


# --- Claude-generated strategies (Phase 4) ----------------------------------

# Names that must never be referenced by generated code. We parse the AST and
# reject these instead of substring-matching (which false-positives on words
# like "import" appearing inside comments or longer identifiers).
_FORBIDDEN_NAMES = frozenset({
    "eval", "exec", "compile", "open", "__import__", "globals", "locals",
    "getattr", "setattr", "delattr", "vars", "input", "exit", "quit",
    "memoryview", "breakpoint",
})

# Claude routinely writes `import pandas as pd` / `import numpy as np` even when
# told not to. Those modules are already injected into the namespace, so we
# allow (only) them and reject every other import.
_ALLOWED_IMPORT_ROOTS = frozenset({"pandas", "numpy"})


def validate_generated_code(code: str) -> None:
    """Statically validate Claude-generated strategy code before exec.

    Parses the source and rejects imports (other than pandas/numpy), dunder
    access, and references to dangerous builtins; confirms a ``compute_target``
    function is defined. Raises ``ValueError`` on any violation (callers map
    this to their own error type).
    """
    if not isinstance(code, str) or not code.strip():
        raise ValueError("generated strategy code is empty")

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"generated code has a syntax error: {exc}") from exc

    has_compute_target = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in _ALLOWED_IMPORT_ROOTS:
                    raise ValueError(f"generated code may not import {alias.name!r}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in _ALLOWED_IMPORT_ROOTS:
                raise ValueError(f"generated code may not import from {node.module!r}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError(f"generated code may not access dunder attribute {node.attr!r}")
        if isinstance(node, ast.Name):
            if node.id in _FORBIDDEN_NAMES:
                raise ValueError(f"generated code may not use {node.id!r}")
            if node.id.startswith("__"):
                raise ValueError(f"generated code may not reference dunder name {node.id!r}")
        if isinstance(node, ast.FunctionDef) and node.name == "compute_target":
            has_compute_target = True

    if not has_compute_target:
        raise ValueError("generated code must define compute_target(df)")


# Minimal safe builtins exposed to generated code.
_SAFE_BUILTINS = {
    name: __builtins__[name] if isinstance(__builtins__, dict) else getattr(__builtins__, name)
    for name in (
        "abs", "min", "max", "round", "len", "range", "sum", "sorted", "enumerate",
        "zip", "float", "int", "bool", "list", "dict", "tuple", "set", "map", "filter",
        "True", "False", "None",
    )
    if (isinstance(__builtins__, dict) and name in __builtins__)
    or (not isinstance(__builtins__, dict) and hasattr(__builtins__, name))
}


def _safe_import(name, *_args, **_kwargs):
    """Restricted ``__import__`` that resolves only pandas/numpy (already loaded)
    so generated `import pandas as pd` / `import numpy as np` lines run."""
    root = name.split(".")[0]
    modules = {"pandas": pd, "numpy": np}
    if root not in modules:
        raise ImportError(f"import of {name!r} is not allowed")
    return modules[root]


def _run_generated(code: str, df: pd.DataFrame) -> pd.Series:
    validate_generated_code(code)

    builtins = {**_SAFE_BUILTINS, "__import__": _safe_import}
    namespace: dict = {"pd": pd, "np": np, "__builtins__": builtins}
    exec(compile(code, "<generated_strategy>", "exec"), namespace)  # noqa: S102
    fn = namespace.get("compute_target")
    if not callable(fn):
        raise ValueError("generated code did not define a callable compute_target")

    raw = fn(df.copy())
    values = np.asarray(getattr(raw, "values", raw), dtype="float64")
    if values.shape[0] != len(df):
        raise ValueError(
            f"compute_target returned {values.shape[0]} values; expected {len(df)}"
        )
    values = np.nan_to_num(values, nan=0.0)
    if (values < 0).any():
        raise ValueError("compute_target returned negative positions (long-only v1)")
    return pd.Series(values, index=df["datetime"].values)


def _sma_crossover(df: pd.DataFrame, fast: int, slow: int, contracts: float) -> pd.Series:
    """Long `contracts` when fast SMA > slow SMA, else flat. Signal lagged one bar
    (decide on bar t-1's close, hold during bar t) to avoid lookahead."""
    close = df["close"]
    signal = (close.rolling(fast).mean() > close.rolling(slow).mean()).astype(float)
    target = (signal.shift(1).fillna(0.0) * contracts)
    return pd.Series(target.values, index=df["datetime"].values)
