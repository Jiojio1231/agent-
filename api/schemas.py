"""Request and response models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = Field(default=None, max_length=128)
    idempotency_key: str | None = Field(default=None, max_length=128)


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str = Field(default="", max_length=500)


class ChatResponse(BaseModel):
    thread_id: str
    final_answer: str
    intent: str
    citations: list[dict] = Field(default_factory=list)
    audit: list[dict] = Field(default_factory=list)
    interrupt: dict | None = None
    error: str | None = None