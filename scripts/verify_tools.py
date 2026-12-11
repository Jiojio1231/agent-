import asyncio
import json
from pathlib import Path

from enterprise_agent.core.config import Settings
from enterprise_agent.core.security import Principal
from enterprise_agent.tools.registry import ToolRegistry


async def main():
    reg = ToolRegistry(Settings())
    p = Principal(tenant_id="demo-tenant", user_id="u1")
    out = {}
    out["search"] = await reg.execute("search_handbook", {"query": "报销标准"}, p)
    out["order"] = await reg.execute("get_order", {"order_id": "ORD-1001"}, p)
    out["missing"] = await reg.execute("get_order", {"order_id": "ORD-NOPE"}, p)
    Path("data/verify_tools.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

asyncio.run(main())