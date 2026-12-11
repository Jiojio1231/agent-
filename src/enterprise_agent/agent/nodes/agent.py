"""LLM planning node: returns tool calls or a final answer."""

from __future__ import annotations

from datetime import UTC, datetime

from langchain_core.messages import AIMessage, SystemMessage

from enterprise_agent.agent.prompts import role_prompt
from enterprise_agent.agent.state import AgentState
from enterprise_agent.core.security import Principal
from enterprise_agent.tools.registry import ToolRegistry


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def make_agent_node(model, registry: ToolRegistry):
    async def agent_node(state: AgentState, config) -> dict:
        configurable = (config or {}).get("configurable") or {}
        principal: Principal = configurable["principal"]
        intent = state.get("intent", "general")

        history = list(state.get("messages") or [])
        for index in range(len(history) - 1, -1, -1):
            if isinstance(history[index], SystemMessage):
                history[index] = SystemMessage(content=role_prompt(intent))
                break
        else:
            history.insert(0, SystemMessage(content=role_prompt(intent)))

        tools = registry.to_langchain_tools(intent, principal)
        runnable = model.bind_tools(tools) if tools else model
        reply: AIMessage = await runnable.ainvoke(history)

        pending = state.get("pending_action")
        if reply.tool_calls and not pending:
            return {
                "messages": [reply],
                "steps": int(state.get("steps") or 0) + 1,
                "audit": [{"step": "agent", "ts": _now(), "intent": intent, "tool_calls": len(reply.tool_calls)}],
            }

        if reply.content:
            return {
                "messages": [reply],
                "final_answer": str(reply.content),
                "audit": [{"step": "agent", "ts": _now(), "intent": intent, "answered": True}],
            }

        return {
            "messages": [AIMessage(content="暂时无法完成该请求，请提供更具体的信息。")],
            "final_answer": "暂时无法完成该请求，请提供更具体的信息。",
            "audit": [{"step": "agent", "ts": _now(), "intent": intent}],
        }

    return agent_node