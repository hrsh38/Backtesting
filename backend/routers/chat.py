"""Multi-turn chat endpoint — the Claude translation layer (Phase 4).

Records the user's message, runs one Claude turn to gather/refine backtest
parameters, and persists the conversation. When Claude has everything, the
validated params + summary are stored on the run and its status moves to
``awaiting_confirmation`` (the user then hits Run).
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.models.backtest_run import BacktestRun
from backend.models.db import get_db
from backend.ratelimit import chat_rate_limit
from backend.schemas.chat import ChatRequest, ChatResponse
from backend.security import get_current_user
from backend.services.claude_translator import ClaudeTranslator, TranslationError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/backtests", tags=["chat"])


@router.post("/{run_id}/chat", response_model=ChatResponse)
def chat(
    run_id: uuid.UUID,
    body: ChatRequest,
    db: Session = Depends(get_db),
    _user: str = Depends(get_current_user),
    _rl: None = Depends(chat_rate_limit),
) -> ChatResponse:
    run = db.get(BacktestRun, run_id)
    if run is None or run.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    conversation = list(run.conversation or [])
    conversation.append({"role": "user", "content": body.message})

    try:
        result = ClaudeTranslator().chat(conversation, body.context.model_dump())
    except TranslationError as exc:
        # Claude produced unusable output — keep the conversation going.
        logger.warning("translation error: %s", exc)
        reply = "Sorry, I had trouble structuring that. Could you rephrase or add detail?"
        conversation.append({"role": "assistant", "content": reply})
        run.conversation = conversation
        db.commit()
        return ChatResponse(reply=reply, ready=False, summary=None, params=None)
    except Exception as exc:  # noqa: BLE001 - upstream (network/auth) failure
        logger.exception("claude call failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Translation service error: {type(exc).__name__}",
        )

    conversation.append({"role": "assistant", "content": result["reply"]})
    run.conversation = conversation

    if result["ready"]:
        run.params = result["params"]
        run.summary = result["summary"]
        run.status = "awaiting_confirmation"

    db.commit()

    return ChatResponse(
        reply=result["reply"],
        ready=result["ready"],
        summary=result["summary"],
        params=result["params"] if result["ready"] else None,
    )
