"""Chat (Claude conversation) schemas."""

from typing import Any, Literal

from pydantic import BaseModel


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatContext(BaseModel):
    """Fixed, user-chosen variables (from the New Backtest dropdowns) sent with
    every chat turn so Claude never has to ask about them."""

    instrument: Literal["ES", "NQ"]
    resolution: Literal["1min", "5min", "15min", "30min", "1hour"]
    start_date: str
    end_date: str
    session: Literal["RTH", "ETH"] = "RTH"


class ChatRequest(BaseModel):
    message: str
    context: ChatContext


class ChatResponse(BaseModel):
    reply: str
    ready: bool = False
    summary: str | None = None
    params: dict[str, Any] | None = None
