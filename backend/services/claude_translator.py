"""Claude translation layer: plain-English strategy chat -> validated params.

The instrument, resolution, session, and date range are chosen up front in the UI
(dropdowns) and passed in as fixed ``context`` — Claude never asks about them. It
only nails down the strategy LOGIC (entry/exit/stops) and, when ready, calls the
``submit_strategy`` tool. Using tool use (rather than free-form JSON in text)
makes the structured output — including the generated ``compute_target`` code —
reliable; the previous JSON-in-text approach failed to parse when finalizing.
"""

import logging

from backend.config import get_settings
from backend.services.strategy_lib import validate_generated_code

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"  # spec's claude-sonnet-4-20250514 is not available
MAX_TOKENS = 4096

SUBMIT_STRATEGY_TOOL = {
    "name": "submit_strategy",
    "description": (
        "Submit the finalized, runnable long-only strategy. Call this as soon as "
        "the entry and exit logic are clear. If the user says things like 'take "
        "your best guess' or 'you decide', make reasonable, clearly-stated choices "
        "and call this tool rather than asking more questions."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "One short sentence, e.g. '21-MA trend on NQ 15-min, Jan 2026'.",
            },
            "confirmation": {
                "type": "string",
                "description": "A short, friendly message telling the user what will be run.",
            },
            "entry_logic": {"type": "string", "description": "Plain-English entry rule."},
            "exit_logic": {"type": "string", "description": "Plain-English exit rule."},
            "stop_loss_pct": {
                "type": "number",
                "description": "Stop loss as percent of entry price. Omit for none.",
            },
            "take_profit_pct": {
                "type": "number",
                "description": "Take profit as percent of entry price. Omit for none.",
            },
            "indicators": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "period": {"type": "integer"},
                    },
                },
            },
            "code": {
                "type": "string",
                "description": (
                    "A Python function `def compute_target(df):` returning a pandas "
                    "Series of contracts to HOLD per bar (0 flat, positive long), one "
                    "value per row of df, same order. df columns: datetime, open, high, "
                    "low, close, volume. MUST shift signals by 1 bar (.shift(1)) to "
                    "avoid look-ahead. Only `pd` and `np` are available — NO imports, "
                    "NO file/network/OS access, NO dunder attributes. Fill warmup NaNs "
                    "with 0."
                ),
            },
        },
        "required": ["summary", "confirmation", "entry_logic", "exit_logic", "code"],
    },
}


class TranslationError(Exception):
    """Raised when Claude's tool output can't be validated."""


def _build_system_prompt(ctx: dict) -> str:
    return f"""You are a professional quantitative analyst helping build ONE intraday \
futures backtest.

The following are ALREADY CHOSEN by the user and FIXED. NEVER ask about them and \
never try to change them:
- Instrument: {ctx['instrument']}  ({'$50/pt ES' if ctx['instrument'] == 'ES' else '$20/pt NQ'})
- Resolution: {ctx['resolution']}
- Session: {ctx['session']}
- Date range: {ctx['start_date']} to {ctx['end_date']}

Your ONLY job is to pin down the strategy LOGIC:
- entry signal, exit signal, optional stop loss (% of entry), optional take profit (%).

Rules:
1. Ask at most one or two short clarifying questions, and only if the logic is
   genuinely ambiguous.
2. If the user says "take your best guess", "you decide", "make it work", etc.,
   DO NOT keep asking — choose sensible, clearly-stated defaults and finalize.
3. Strategies are LONG-ONLY for now. If asked for shorts, explain and adapt to long-only.
4. When the entry/exit logic is clear enough to run, CALL the submit_strategy tool.
   Otherwise, reply in plain text with your question. Keep replies concise.
"""


def _validate_code(code: str) -> None:
    try:
        validate_generated_code(code)
    except ValueError as exc:
        raise TranslationError(str(exc)) from exc


class ClaudeTranslator:
    def __init__(self, api_key: str | None = None):
        settings = get_settings()
        self.api_key = api_key or settings.anthropic_api_key
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")

    def chat(self, conversation: list[dict], context: dict) -> dict:
        """Run one turn. ``conversation`` is the [{role, content}] history ending
        with the user's latest message. ``context`` carries the fixed
        instrument/resolution/session/start_date/end_date. Returns
        {reply, ready, summary, params}."""
        from anthropic import Anthropic

        client = Anthropic(api_key=self.api_key)
        messages = [{"role": m["role"], "content": m["content"]} for m in conversation]

        resp = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=_build_system_prompt(context),
            tools=[SUBMIT_STRATEGY_TOOL],
            messages=messages,
        )

        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        tool = next(
            (b for b in resp.content
             if getattr(b, "type", None) == "tool_use" and b.name == "submit_strategy"),
            None,
        )

        if tool is None:
            # Plain-text clarifying question.
            return {
                "reply": text.strip() or "Could you tell me a bit more about the strategy?",
                "ready": False,
                "summary": None,
                "params": None,
            }

        strat = tool.input or {}
        _validate_code(strat.get("code", ""))

        params = {
            "instrument": context["instrument"],
            "resolution": context["resolution"],
            "start_date": context["start_date"],
            "end_date": context["end_date"],
            "session": context["session"],
            "indicators": strat.get("indicators", []),
            "entry_logic": strat.get("entry_logic", ""),
            "exit_logic": strat.get("exit_logic", ""),
            "stop_loss_pct": strat.get("stop_loss_pct"),
            "take_profit_pct": strat.get("take_profit_pct"),
            "position_size": "1_contract",
            "direction": "long_only",
            "strategy": {"type": "generated", "code": strat["code"]},
        }
        reply = text.strip() or strat.get("confirmation") or "Ready to run."
        return {"reply": reply, "ready": True, "summary": strat.get("summary"), "params": params}
