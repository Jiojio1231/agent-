"""Intent routing node."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from enterprise_agent.agent.state import AgentState

KNOWLEDGE_WORDS = ("制度", "报销", "年假", "采购", "流程", "规定", "政策", "标准")
ORDER_WORDS = ("订单", "退款", "物流", "发货", "工单", "投诉", "售后")
ORDER_ID_RE = re.compile(r"ORD[-\s]?\d{3,}", re.IGNORECASE)


def classify(text: str) -> str:
    if ORDER_ID_RE.search(text) or any(word in text for word in ORDER_WORDS):
        return "order"
    if any(word in text for word in KNOWLEDGE_WORDS):
        return "knowledge"
    return "general"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


async def supervisor(state: AgentState) -> dict:
    text = state.get("input_text") or ""
    intent = classify(text)
    return {
        "intent": intent,
        "audit": [{"step": "supervisor", "ts": _now(), "intent": intent}],
    }