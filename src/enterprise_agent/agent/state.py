"""LangGraph state schema.

Reducers matter: `messages` uses add_messages so nodes can return only new
messages, and `audit`/`citations` use list concatenation so parallel or
sequential nodes accumulate instead of overwriting.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class PendingAction(TypedDict, total=False):
    id: str
    tool: str
    args: dict[str, Any]
    tool_call_id: str
    reason: str


class Approval(TypedDict, total=False):
    decision: str  # approve | reject
    comment: str
    decided_by: str


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    thread_id: str
    tenant_id: str
    user_id: str
    roles: list[str]
    model_name: str
    input_text: str
    intent: str
    steps: int
    pending_action: PendingAction | None
    approval: Approval | None
    citations: Annotated[list[dict[str, Any]], operator.add]
    audit: Annotated[list[dict[str, Any]], operator.add]
    final_answer: str | None
    error: str | None


INTENTS = ("knowledge", "order", "general")
