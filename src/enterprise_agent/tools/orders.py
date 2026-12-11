"""Order domain tools backed by deterministic in-memory fixtures."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from enterprise_agent.tools.base import ToolResult

ORDERS: dict[str, dict] = {
    "ORD-1001": {
        "order_id": "ORD-1001",
        "status": "已签收",
        "amount": 3280.00,
        "item": "人体工学椅",
        "tenant_id": "demo-tenant",
        "note": "签收后 3 天内可申请无理由退款。",
    },
    "ORD-1002": {
        "order_id": "ORD-1002",
        "status": "已签收",
        "amount": 8999.00,
        "item": "高性能笔记本",
        "tenant_id": "demo-tenant",
        "note": "单笔超过 5000 元，退款需财务主管审批。",
    },
    "ORD-1003": {
        "order_id": "ORD-1003",
        "status": "运输中",
        "amount": 459.00,
        "item": "机械键盘",
        "tenant_id": "demo-tenant",
        "note": "运输中订单可拒收，或签收后申请退款。",
    },
}


async def get_order(order_id: str, tenant_id: str = "demo-tenant", **_: object) -> ToolResult:
    order = ORDERS.get(order_id.upper())
    if not order or order["tenant_id"] != tenant_id:
        return ToolResult(
            ok=False,
            error={"code": "not_found", "message": f"订单 {order_id} 不存在"},
        )
    return ToolResult(ok=True, data=dict(order))


async def refund_order(
    order_id: str,
    reason: str = "",
    tenant_id: str = "demo-tenant",
    **_: object,
) -> ToolResult:
    order = ORDERS.get(order_id.upper())
    if not order or order["tenant_id"] != tenant_id:
        return ToolResult(
            ok=False,
            error={"code": "not_found", "message": f"订单 {order_id} 不存在"},
        )
    if order["status"] == "已退款":
        return ToolResult(
            ok=False,
            error={"code": "conflict", "message": "该订单已退款，请勿重复提交"},
        )
    refund_id = f"RF-{datetime.now(UTC):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    order["status"] = "已退款"
    return ToolResult(
        ok=True,
        data={
            "order_id": order["order_id"],
            "amount": order["amount"],
            "refund_id": refund_id,
            "reason": reason,
        },
    )


async def create_ticket(
    subject: str,
    detail: str = "",
    tenant_id: str = "demo-tenant",
    **_: object,
) -> ToolResult:
    ticket_id = f"TK-{uuid.uuid4().hex[:8].upper()}"
    return ToolResult(
        ok=True,
        data={
            "ticket_id": ticket_id,
            "subject": subject[:200],
            "detail": detail[:1000],
            "status": "open",
            "tenant_id": tenant_id,
        },
    )