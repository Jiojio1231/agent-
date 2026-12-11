"""Tool contracts and result envelope."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_schema: dict[str, Any]
    handler: Callable[..., Awaitable[dict[str, Any]]]
    allowed_roles: tuple[str, ...] = ("member",)
    side_effect: bool = False
    requires_approval: bool = False
    timeout_seconds: float | None = None


@dataclass
class ToolResult:
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: dict[str, Any] | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"ok": self.ok, "data": self.data}
        if self.error:
            payload["error"] = self.error
        if self.meta:
            payload["meta"] = self.meta
        return payload