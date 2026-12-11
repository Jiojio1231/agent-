"""Tool execution node with RBAC, timeout and approval gating."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from langchain_core.messages import ToolMessage

from enterprise_agent.agent.state import AgentState, PendingAction
from enterprise_agent.core.security import Principal
from enterprise_agent.tools.registry import TOOL_SPECS, ToolRegistry


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def make_tools_node(registry: ToolRegistry):
    async def tools_node(state: AgentState, config) -> dict:
        configurable = (config or {}).get("configurable") or {}
        principal: Principal = configurable["principal"]
        messages = list(state.get("messages") or [])
        last = messages[-1] if messages else None
        if last is None or not getattr(last, "tool_calls", None):
            return {"audit": [{"step": "tools", "ts": _now(), "note": "no_tool_calls"}]}

        out: list[ToolMessage] = []
        pending: PendingAction | None = None
        audit: list[dict] = []
        citations: list[dict] = []

        for call in last.tool_calls:
            name = call["name"]
            args = dict(call.get("args") or {})
            spec = TOOL_SPECS.get(name)

            if spec is not None and spec.requires_approval:
                if pending is not None:
                    out.append(
                        ToolMessage(
                            content="一次只能提交一个需要审批的操作，请分开处理。",
                            tool_call_id=call["id"],
                            name=name,
                            status="error",
                        )
                    )
                    continue
                pending = PendingAction(
                    id=call["id"],
                    tool=name,
                    args=args,
                    tool_call_id=call["id"],
                    reason=str(args.get("reason", "高风险操作")),
                )
                audit.append(
                    {"step": "tools", "ts": _now(), "tool": name, "status": "pending_approval"}
                )
                continue

            result = await registry.execute(name, args, principal)
            if name == "search_handbook" and result.get("ok"):
                for hit in result["data"].get("hits", []):
                    citations.append(
                        {"id": hit["id"], "title": hit["title"], "source": hit["source"]}
                    )
            status = "success" if result.get("ok") else "error"
            out.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=call["id"],
                    name=name,
                    status=status,
                )
            )
            audit.append({"step": "tools", "ts": _now(), "tool": name, "status": status})

        return {
            "messages": out,
            "pending_action": pending,
            "citations": citations,
            "audit": audit,
        }

    return tools_node