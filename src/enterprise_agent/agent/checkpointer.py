"""Checkpoint backends: in-memory for tests, SQLite for durable runs."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from enterprise_agent.core.config import Settings
from enterprise_agent.core.errors import AppError


@dataclass
class CheckpointBackend:
    checkpointer: Any
    connection: Any = None

    async def aclose(self) -> None:
        if self.connection is not None:
            await self.connection.close()


async def create_checkpoint_backend(settings: Settings) -> CheckpointBackend:
    if settings.checkpointer == "memory":
        return CheckpointBackend(checkpointer=InMemorySaver())

    import aiosqlite
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        conn = await aiosqlite.connect(str(settings.database_path))
        await conn.execute("PRAGMA journal_mode=WAL")
        checkpointer = AsyncSqliteSaver(conn)
        await checkpointer.setup()
        return CheckpointBackend(checkpointer=checkpointer, connection=conn)
    except (OSError, sqlite3.Error) as exc:
        raise AppError(
            code="checkpoint_unavailable",
            message=f"无法初始化持久化存储：{exc}",
            status_code=503,
        ) from exc