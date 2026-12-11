"""Application service wrapping the compiled LangGraph."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from enterprise_agent.agent.checkpointer import create_checkpoint_backend
from enterprise_agent.agent.graph import build_agent_graph
from enterprise_agent.agent.llm import ChatModelFactory
from enterprise_agent.core.config import Settings
from enterprise_agent.core.errors import ConflictError, NotFoundError
from enterprise_agent.core.security import Principal
from enterprise_agent.tools.registry import ToolRegistry

logger = logging.getLogger("enterprise_agent.service")


@dataclass
class RunResult:
    thread_id: str
    final_answer: str
    intent: str
    citations: list[dict[str, Any]]
    audit: list[dict[str, Any]]
    interrupt: dict[str, Any] | None
    error: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "final_answer": self.final_answer,
            "intent": self.intent,
            "citations": self.citations,
            "audit": self.audit,
            "interrupt": self.interrupt,
            "error": self.error,
        }


def _config(thread_id: str, principal: Principal) -> dict:
    return {"configurable": {"thread_id": thread_id, "principal": principal}}


def _interrupt_payload(state_values: dict, snapshot: Any) -> dict[str, Any] | None:
    interrupts = list(getattr(snapshot, "interrupts", ()) or ())
    if not interrupts:
        return None
    item = interrupts[0]
    return {
        "interrupt_id": item.id,
        "type": "approval_required",
        "action": item.value,
        "pending_action": state_values.get("pending_action"),
    }


class AgentService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.registry = ToolRegistry(settings)
        self._backend = None
        self.graph = None
        self.metrics = None

    async def startup(self) -> None:
        self._backend = await create_checkpoint_backend(self.settings)
        model = ChatModelFactory(self.settings).create()
        self.graph = build_agent_graph(
            self.settings, model, self.registry, self._backend.checkpointer
        )

    async def shutdown(self) -> None:
        if self._backend is not None:
            await self._backend.aclose()

    async def run(
        self,
        *,
        text: str,
        principal: Principal,
        thread_id: str,
        idempotency_key: str | None = None,
    ) -> RunResult:
        inputs = {
            "messages": [HumanMessage(content=text)],
            "input_text": text,
            "thread_id": thread_id,
            "tenant_id": principal.tenant_id,
            "user_id": principal.user_id,
            "roles": list(principal.roles),
        }
        config = _config(thread_id, principal)
        config["configurable"]["idempotency_key"] = idempotency_key
        try:
            await self.graph.ainvoke(inputs, config=config)
        except Exception as exc:  # noqa: BLE001 - converted to a stable API error
            logger.exception("agent_run_failed", extra={"extra_fields": {"thread_id": thread_id}})
            raise
        return await self._result(thread_id, principal)

    async def resume(
        self,
        *,
        thread_id: str,
        decision: str,
        principal: Principal,
        comment: str = "",
    ) -> RunResult:
        config = _config(thread_id, principal)
        snapshot = await self.graph.aget_state(config)
        if not snapshot.interrupts:
            raise ConflictError("该会话没有待审批的操作")
        await self.graph.ainvoke(
            Command(
                resume={
                    "decision": decision,
                    "comment": comment,
                    "decided_by": principal.user_id,
                }
            ),
            config=config,
        )
        return await self._result(thread_id, principal)

    async def stream(
        self,
        *,
        text: str,
        principal: Principal,
        thread_id: str,
    ) -> AsyncIterator[str]:
        config = _config(thread_id, principal)
        inputs = {
            "messages": [HumanMessage(content=text)],
            "input_text": text,
            "thread_id": thread_id,
            "tenant_id": principal.tenant_id,
            "user_id": principal.user_id,
            "roles": list(principal.roles),
        }
        yield self._sse("start", {"thread_id": thread_id})
        try:
            async for update in self.graph.astream(inputs, config=config, stream_mode="updates"):
                for node, payload in update.items():
                    yield self._sse(
                        "node",
                        {"node": node, "payload": self._serialise(payload)},
                    )
        except Exception as exc:  # noqa: BLE001 - stream error is reported as an event
            logger.exception("agent_stream_failed")
            yield self._sse("error", {"message": str(exc)})
            return

        result = await self._result(thread_id, principal)
        if result.interrupt:
            yield self._sse("interrupt", result.interrupt)
        else:
            yield self._sse("final", {"final_answer": result.final_answer})
        yield self._sse("done", {"thread_id": thread_id})

    async def history(self, thread_id: str, principal: Principal) -> dict[str, Any]:
        config = _config(thread_id, principal)
        snapshot = await self.graph.aget_state(config)
        if not snapshot.values:
            raise NotFoundError("会话不存在")
        messages = []
        for message in snapshot.values.get("messages", []):
            kind = type(message).__name__.replace("Message", "").lower()
            messages.append({"role": kind, "content": str(message.content)})
        return {
            "thread_id": thread_id,
            "messages": messages,
            "intent": snapshot.values.get("intent"),
            "pending_action": snapshot.values.get("pending_action"),
            "interrupt": _interrupt_payload(snapshot.values, snapshot),
            "next": list(snapshot.next),
        }

    async def _result(self, thread_id: str, principal: Principal) -> RunResult:
        config = _config(thread_id, principal)
        snapshot = await self.graph.aget_state(config)
        values = snapshot.values or {}
        return RunResult(
            thread_id=thread_id,
            final_answer=values.get("final_answer") or "",
            intent=values.get("intent") or "general",
            citations=list(values.get("citations") or []),
            audit=list(values.get("audit") or []),
            interrupt=_interrupt_payload(values, snapshot),
            error=values.get("error"),
        )

    @staticmethod
    def _sse(event: str, data: dict[str, Any]) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    @classmethod
    def _serialise(cls, payload: Any) -> Any:
        if isinstance(payload, dict):
            return {key: cls._serialise(value) for key, value in payload.items()}
        if isinstance(payload, (list, tuple)):
            return [cls._serialise(item) for item in payload]
        if hasattr(payload, "content"):
            return {"role": type(payload).__name__, "content": str(payload.content)}
        return payload