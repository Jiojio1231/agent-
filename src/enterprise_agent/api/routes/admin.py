"""Read-only tool catalogue for operators and learners."""

from __future__ import annotations

from fastapi import APIRouter

from enterprise_agent.api.deps import PrincipalDep
from enterprise_agent.core.errors import PermissionDenied
from enterprise_agent.tools.registry import TOOL_SPECS

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/tools", summary="List registered tools")
async def list_tools(principal: PrincipalDep) -> dict:
    if not principal.can(("admin", "owner")):
        raise PermissionDenied("仅管理员可查看工具目录")
    return {
        "tools": [
            {
                "name": spec.name,
                "description": spec.description,
                "args_schema": spec.args_schema,
                "allowed_roles": list(spec.allowed_roles),
                "side_effect": spec.side_effect,
                "requires_approval": spec.requires_approval,
            }
            for spec in TOOL_SPECS.values()
        ]
    }