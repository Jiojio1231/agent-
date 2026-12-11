"""Chat, streaming and thread endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from enterprise_agent.api.deps import PrincipalDep
from enterprise_agent.api.schemas import (
    ApprovalRequest,
    ChatRequest,
    ChatResponse,
    ModelCatalogResponse,
)

router = APIRouter(prefix="/api/v1", tags=["agent"])


def _service(request: Request):
    return request.app.state.container.agent_service


@router.post("/chat", response_model=ChatResponse, summary="Run the agent once")
async def chat(body: ChatRequest, request: Request, principal: PrincipalDep) -> ChatResponse:
    thread_id = body.thread_id or f"thr_{uuid.uuid4().hex}"
    result = await _service(request).run(
        text=body.message,
        principal=principal,
        thread_id=thread_id,
        idempotency_key=body.idempotency_key,
        model=body.model,
    )
    return ChatResponse(**result.as_dict())


@router.post("/chat/stream", summary="Stream agent progress as SSE")
async def chat_stream(body: ChatRequest, request: Request, principal: PrincipalDep):
    thread_id = body.thread_id or f"thr_{uuid.uuid4().hex}"

    async def events():
        async for chunk in _service(request).stream(
            text=body.message,
            principal=principal,
            thread_id=thread_id,
            model=body.model,
        ):
            yield chunk

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


@router.get("/models", response_model=ModelCatalogResponse, summary="List available models")
async def list_models(
    request: Request,
    _: PrincipalDep,
    refresh: bool = False,
) -> ModelCatalogResponse:
    result = await _service(request).list_models(refresh=refresh)
    return ModelCatalogResponse(**result)


@router.get("/threads/{thread_id}", summary="Read conversation state")
async def read_thread(thread_id: str, request: Request, principal: PrincipalDep) -> dict:
    return await _service(request).history(thread_id, principal)


@router.post(
    "/threads/{thread_id}/approval",
    response_model=ChatResponse,
    summary="Approve or reject",
)
async def approve(
    thread_id: str,
    body: ApprovalRequest,
    request: Request,
    principal: PrincipalDep,
) -> ChatResponse:
    result = await _service(request).resume(
        thread_id=thread_id,
        decision=body.decision,
        principal=principal,
        comment=body.comment,
    )
    return ChatResponse(**result.as_dict())
