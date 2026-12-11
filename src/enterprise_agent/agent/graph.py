"""LangGraph wiring for the enterprise agent."""

from __future__ import annotations

from functools import partial
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from enterprise_agent.agent.nodes.agent import make_agent_node
from enterprise_agent.agent.nodes.approval import make_approval_nodes
from enterprise_agent.agent.nodes.finalize import finalize
from enterprise_agent.agent.nodes.guard import make_guard
from enterprise_agent.agent.nodes.supervisor import supervisor
from enterprise_agent.agent.nodes.tools import make_tools_node
from enterprise_agent.agent.state import AgentState
from enterprise_agent.core.config import Settings
from enterprise_agent.tools.registry import ToolRegistry


def _last_ai_message(state: AgentState) -> AIMessage | None:
    for message in reversed(state.get("messages") or []):
        if isinstance(message, AIMessage):
            return message
    return None


def route_after_guard(state: AgentState) -> str:
    if state.get("error") in {"prompt_injection", "input_too_long"}:
        return "blocked"
    return "continue"


def route_after_supervisor(state: AgentState) -> str:
    return "agent"


def route_after_agent(state: AgentState, max_steps: int) -> str:
    if state.get("pending_action"):
        return "approval"
    message = _last_ai_message(state)
    if message is not None and message.tool_calls:
        return "tools"
    return "finalize"


def route_after_tools(state: AgentState, max_steps: int) -> str:
    if state.get("pending_action"):
        return "approval"
    if int(state.get("steps") or 0) >= max_steps:
        return "finalize_limit"
    return "agent"


async def step_limit_finalize(state: AgentState) -> dict:
    return {
        "error": "step_limit",
        "final_answer": "处理步骤超过上限，已停止本次运行。请把问题拆小一些再试。",
    }


def build_agent_graph(
    settings: Settings,
    model: Any,
    registry: ToolRegistry,
    checkpointer: Any = None,
):
    guard = make_guard(settings)
    agent_node = make_agent_node(model, registry)
    tools_node = make_tools_node(registry)
    approval_gate, act, respond_after_act = make_approval_nodes(registry)

    graph = StateGraph(AgentState)
    graph.add_node("guard", guard)
    graph.add_node("supervisor", supervisor)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("approval_gate", approval_gate)
    graph.add_node("act", act)
    graph.add_node("respond", respond_after_act)
    graph.add_node("step_limit", step_limit_finalize)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "guard")
    graph.add_conditional_edges(
        "guard",
        route_after_guard,
        {"blocked": END, "continue": "supervisor"},
    )
    graph.add_conditional_edges("supervisor", route_after_supervisor, {"agent": "agent"})
    graph.add_conditional_edges(
        "agent",
        partial(route_after_agent, max_steps=settings.max_agent_steps),
        {"tools": "tools", "approval": "approval_gate", "finalize": "finalize"},
    )
    graph.add_conditional_edges(
        "tools",
        partial(route_after_tools, max_steps=settings.max_agent_steps),
        {"agent": "agent", "approval": "approval_gate", "finalize_limit": "step_limit"},
    )
    graph.add_edge("step_limit", "finalize")
    graph.add_edge("approval_gate", "act")
    graph.add_edge("act", "respond")
    graph.add_edge("respond", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile(checkpointer=checkpointer, name="enterprise_agent")