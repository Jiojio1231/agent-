"""FastAPI dependencies: container, service, principal."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader

from enterprise_agent.core.security import Principal, authenticate

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_container(request: Request) -> object:
    return request.app.state.container


def get_settings(request: Request):
    return request.app.state.container.settings


def get_service(request: Request):
    return request.app.state.container.agent_service


async def current_principal(
    request: Request,
    _: str | None = Security(api_key_header),
) -> Principal:
    cached = getattr(request.state, "principal", None)
    if cached is not None:
        return cached
    settings = request.app.state.container.settings
    principal = authenticate(request, settings)
    request.state.principal = principal
    return principal


Container = Annotated[object, Depends(get_container)]
Service = Annotated[object, Depends(get_service)]
PrincipalDep = Annotated[Principal, Depends(current_principal)]