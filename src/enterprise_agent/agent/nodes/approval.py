"""Human-in-the-loop approval and side-effect execution."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import interrupt

from enterprise_agent.agent.state import AgentState
from enterprise_agent.core.security import Principal
from enterprise_agent.tools.registry import TOOL_SPECS, ToolRegistry


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _principal_from(state: AgentState, config) -> Principal:
    configurable = (config or {}).get("configurable") or {}
    principal = configurable.get("principal")
    if principal is not None:
        return principal
    return Principal(
        tenant_id=state.get("tenant_id", "demo-tenant"),
        user_id=state.get("user_id", "anonymous"),
    )


def make_approval_nodes(registry: ToolRegistry):
    async def approval_gate(state: AgentState) -> dict:
        pending = state.get("pending_action")
        if not pending:
            return {"approval": None}

        spec = TOOL_SPECS.get(pending["tool"])
        decision = interrupt(
            {
                "type": "approval_required",
                "action_id": pending["id"],
                "tool": pending["tool"],
                "args": pending["args"],
                "reason": pending.get("reason", ""),
                "side_effect": bool(spec and spec.side_effect),
            }
        )
        if isinstance(decision, bool):
            decision = {"decision": "approve" if decision else "reject", "comment": ""}
        if not isinstance(decision, dict):
            decision = {"decision": "reject", "comment": "审批输入无法识别"}
        return {
            "approval": {
                "decision": "approve" if decision.get("decision") == "approve" else "reject",
                "comment": str(decision.get("comment", ""))[:500],
                "decided_by": str(decision.get("decided_by", "")),
            }
        }

    async def act(state: AgentState, config) -> dict:
        pending = state.get("pending_action")
        approval = state.get("approval") or {}
        if not pending:
            return {}

        if approval.get("decision") != "approve":
            comment = approval.get("comment") or ""
            message = "该操作已被人工审批拒绝。" + (f"审批意见：{comment}" if comment else "")
            return {
                "messages": [
                    ToolMessage(
                        content=message,
                        tool_call_id=pending["tool_call_id"],
                        name=pending["tool"],
                    )
                ],
                "pending_action": None,
                "final_answer": message,
                "audit": [
                    {"step": "approval", "ts": _now(), "tool": pending["tool"], "status": "rejected"}
                ],
            }

        principal = _principal_from(state, config)
        result = await registry.execute(pending["tool"], pending["args"], principal)
        return {
            "messages": [
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=pending["tool_call_id"],
                    name=pending["tool"],
                    status="success" if result.get("ok") else "error",
                )
            ],
            "pending_action": None,
            "audit": [
                {
                    "step": "approval",
                    "ts": _now(),
                    "tool": pending["tool"],
                    "status": "approved",
                    "result": "ok" if result.get("ok") else "error",
                }
            ],
        }

    async def respond_after_act(state: AgentState) -> dict:
        if state.get("final_answer"):
            return {}
        last = (state.get("messages") or [])[-1]
        content = str(last.content)
        final = content
        try:
            payload = json.loads(content)
            data = payload.get("data") or {}
            if payload.get("ok") and data.get("refund_id"):
                final = (
                    f"退款已受理：订单 {data['order_id']}，金额 ¥{data.get('amount', 0):.2f}，"
                    f"退款单号 {data['refund_id']}。预计 3 个工作日内到账。"
                )
            elif not payload.get("ok"):
                final = f"操作未完成：{(payload.get('error') or {}).get('message', '未知错误')}"
        except ValueError:
            pass
        return {"final_answer": final, "messages": [AIMessage(content=final)]}

    return approval_gate, act, respond_after_act