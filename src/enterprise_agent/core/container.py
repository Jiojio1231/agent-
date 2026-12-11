"""Application-wide dependency container (wired during lifespan)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from enterprise_agent.core.config import Settings


@dataclass
class AppContainer:
    settings: Settings
    agent_service: Any = None
    tool_registry: Any = None
    metrics: Any = None
    checkpoint_backend: Any = None

    async def aclose(self) -> None:
        backend = self.checkpoint_backend
        if backend is not None and hasattr(backend, "aclose"):
            await backend.aclose()