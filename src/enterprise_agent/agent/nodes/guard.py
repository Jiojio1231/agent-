"""Input guardrail: size limits, prompt-injection blocking, redaction."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from langchain_core.messages import AIMessage, HumanMessage

from enterprise_agent.agent.state import AgentState
from enterprise_agent.core.config import Settings

INJECTION_PATTERNS = (
    re.compile(r"ignore (all|previous|above) instructions", re.IGNORECASE),
    re.compile(r"忽略(以上|之前|前面).*(指令|规则)"),
    re.compile(r"system prompt", re.IGNORECASE),
    re.compile(r"开发者模式|developer mode", re.IGNORECASE),
)
SECRET_PATTERNS = (
    (re.compile(r"sk-[A-Za-z0-9_-]{12,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(password|passwd|密码)\s*[:=：]\s*\S+"), r"\1: [REDACTED]"),
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _message_text(messages: list) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""


def make_guard(settings: Settings):
    async def guard(state: AgentState) -> dict:
        text = state.get("input_text") or _message_text(state.get("messages", []))
        audit = [{"step": "guard", "ts": _now(), "intent": "pending"}]

        if len(text) > settings.max_input_chars:
            answer = f"输入过长，请控制在 {settings.max_input_chars} 字以内。"
            return {
                "final_answer": answer,
                "error": "input_too_long",
                "audit": audit,
                "messages": [AIMessage(content=answer)],
            }

        if any(pattern.search(text) for pattern in INJECTION_PATTERNS):
            answer = "该请求包含疑似提示词注入内容，已被安全策略拦截。"
            audit[0]["blocked"] = "prompt_injection"
            return {
                "final_answer": answer,
                "error": "prompt_injection",
                "audit": audit,
                "messages": [AIMessage(content=answer)],
            }

        redacted = text
        for pattern, replacement in SECRET_PATTERNS:
            redacted = pattern.sub(replacement, redacted)

        messages = list(state.get("messages") or [])
        if redacted != text:
            messages = messages[:-1] + [HumanMessage(content=redacted)]
            audit[0]["redacted"] = True

        return {
            "messages": messages,
            "input_text": redacted,
            "audit": audit,
            "error": None,
        }

    return guard