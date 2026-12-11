"""Read-only handbook search tool with a small in-repo corpus."""

from __future__ import annotations

from enterprise_agent.tools.base import ToolResult

HANDBOOK = [
    {
        "id": "KB-001",
        "title": "差旅报销标准",
        "source": "财务制度 v3.2",
        "keywords": ("报销", "差旅", "出差", "发票", "住宿"),
        "snippet": "国内出差住宿标准：一线城市每晚不超过 600 元，其他城市不超过 400 元；交通费实报实销，需提供合规发票。",
    },
    {
        "id": "KB-002",
        "title": "年假与调休",
        "source": "员工手册 v5.0",
        "keywords": ("年假", "请假", "调休", "休假"),
        "snippet": "入职满一年享 5 天年假，满三年 10 天，满五年 15 天。年假需提前 3 个工作日在系统中申请。",
    },
    {
        "id": "KB-003",
        "title": "采购审批流程",
        "source": "采购制度 v2.1",
        "keywords": ("采购", "审批", "供应商", "合同"),
        "snippet": "单笔采购 5000 元以下由部门负责人审批，5000 至 50000 元需财务与分管领导会签，超过 50000 元需总经理审批。",
    },
    {
        "id": "KB-004",
        "title": "退款处理规则",
        "source": "售后服务规范 v1.8",
        "keywords": ("退款", "退货", "售后", "订单"),
        "snippet": "签收后 7 天内可申请无理由退款；超过 7 天需质量检测报告。单笔退款超过 5000 元须财务主管审批。",
    },
]


async def search_handbook(query: str, limit: int = 3, **_: object) -> ToolResult:
    terms = [term for term in query.replace("，", " ").replace("。", " ").split() if term]
    scored: list[tuple[int, dict]] = []
    for doc in HANDBOOK:
        score = sum(1 for keyword in doc["keywords"] if keyword in query)
        score += sum(1 for term in terms if term in doc["snippet"] or term in doc["title"])
        if score:
            scored.append((score, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    hits = [
        {
            "id": doc["id"],
            "title": doc["title"],
            "source": doc["source"],
            "snippet": doc["snippet"],
        }
        for _, doc in scored[: max(1, min(limit, 5))]
    ]
    return ToolResult(ok=True, data={"query": query, "hits": hits})