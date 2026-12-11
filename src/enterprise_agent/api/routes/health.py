"""Liveness, readiness and identity endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

from enterprise_agent.api.deps import PrincipalDep

router = APIRouter(tags=["system"])


@router.get("/healthz", summary="Liveness probe")
async def healthz() -> dict:
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe")
async def readyz(request: Request) -> dict:
    container = request.app.state.container
    settings = container.settings
    checks = {
        "data_dir": settings.data_dir.is_dir(),
        "agent_service": container.agent_service is not None,
    }
    return {"status": "ok" if all(checks.values()) else "degraded", "checks": checks}


@router.get("/api/v1/whoami", tags=["system"], summary="Current principal")
async def whoami(principal: PrincipalDep) -> dict:
    return {
        "tenant_id": principal.tenant_id,
        "user_id": principal.user_id,
        "roles": list(principal.roles),
    }