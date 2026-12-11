"""Tool registry enforcing RBAC, timeouts and a uniform envelope."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from langchain_core.tools import StructuredTool

from enterprise_agent.core.config import Settings
from enterprise_agent.core.security import Principal
from enterprise_agent.tools.base import ToolResult, ToolSpec
from enterprise_agent.tools.knowledge import search_handbook
from enterprise_agent.tools.orders import create_ticket, get_order, refund_order

logger = logging.getLogger("enterprise_agent.tools")

TOOL_SPECS: dict[str, ToolSpec] = {
    "search_handbook": ToolSpec(
        name="search_handbook",
        description="检索企业制度库，例如报销标准、年假、采购审批、退款规则。",
        args_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索关键词或问题"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 5, "default": 3},
            },
            "required": ["query"],
        },
        handler=search_handbook,
        allowed_roles=("member",),
    ),
    "get_order": ToolSpec(
        name="get_order",
        description="按订单号查询订单状态、金额和商品信息。",
        args_schema={
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "例如 ORD-1001"}},
            "required": ["order_id"],
        },
        handler=get_order,
        allowed_roles=("member",),
    ),
    "create_ticket": ToolSpec(
        name="create_ticket",
        description="创建售后或人工跟进工单。",
        args_schema={
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "detail": {"type": "string"},
            },
            "required": ["subject"],
        },
        handler=create_ticket,
        allowed_roles=("member",),
        side_effect=True,
    ),
    "refund_order": ToolSpec(
        name="refund_order",
        description="为订单发起退款。属于高风险副作用操作，必须先经人工审批。",
        args_schema={
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["order_id"],
        },
        handler=refund_order,
        allowed_roles=("member",),
        side_effect=True,
        requires_approval=True,
    ),
}


def tool_metadata(name: str) -> dict[str, Any]:
    spec = TOOL_SPECS[name]
    return {
        "name": spec.name,
        "description": spec.description,
        "args_schema": spec.args_schema,
        "side_effect": spec.side_effect,
        "requires_approval": spec.requires_approval,
    }


class ToolRegistry:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._by_intent = {
            "knowledge": ("search_handbook",),
            "order": ("get_order", "create_ticket", "refund_order"),
            "general": (),
        }

    def names_for_intent(self, intent: str) -> tuple[str, ...]:
        return self._by_intent.get(intent, ())

    def to_langchain_tools(self, intent: str, principal: Principal):
        tools = []
        for name in self.names_for_intent(intent):
            spec = TOOL_SPECS[name]

            async def runner(_spec=spec, **kwargs):
                return await self.execute(_spec.name, kwargs, principal)

            tools.append(
                StructuredTool(
                    name=spec.name,
                    description=spec.description,
                    args_schema=spec.args_schema,
                    coroutine=runner,
                )
            )
        return tools

    async def execute(
        self,
        name: str,
        args: dict[str, Any],
        principal: Principal,
    ) -> dict[str, Any]:
        spec = TOOL_SPECS.get(name)
        if spec is None:
            return ToolResult(
                ok=False, error={"code": "unknown_tool", "message": f"未知工具：{name}"}
            ).as_dict()
        if principal.roles and not principal.can(spec.allowed_roles):
            return ToolResult(
                ok=False,
                error={"code": "permission_denied", "message": "没有权限调用此工具"},
            ).as_dict()

        timeout = spec.timeout_seconds or self.settings.tool_timeout_seconds
        started = time.perf_counter()
        try:
            result = await asyncio.wait_for(
                spec.handler(**args, tenant_id=principal.tenant_id),
                timeout=timeout,
            )
        except TimeoutError:
            result = ToolResult(
                ok=False, error={"code": "timeout", "message": "工具执行超时"}
            )
        except TypeError as exc:
            result = ToolResult(
                ok=False,
                error={"code": "bad_arguments", "message": f"工具参数错误：{exc}"},
            )
        except Exception as exc:
            logger.exception("tool_failed", extra={"extra_fields": {"tool": name}})
            result = ToolResult(
                ok=False,
                error={"code": "tool_error", "message": f"工具执行失败：{exc}"},
            )

        payload = result.as_dict()
        payload.setdefault("meta", {})["duration_ms"] = round(
            (time.perf_counter() - started) * 1000, 2
        )
        return payload