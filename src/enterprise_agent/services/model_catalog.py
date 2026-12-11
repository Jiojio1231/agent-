"""Discovery and validation for models exposed by the configured AI service."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from enterprise_agent.core.config import Settings
from enterprise_agent.core.errors import ModelCatalogError, ValidationError


class ModelCatalog:
    """Cache the provider model list and validate per-request model selection."""

    def __init__(self, settings: Settings, *, cache_ttl_seconds: float = 60.0) -> None:
        self.settings = settings
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[str, Any] | None = None
        self._cached_at = 0.0
        self._lock = asyncio.Lock()

    @property
    def default_model(self) -> str:
        if self.settings.llm_provider == "scripted":
            return "scripted"
        return self.settings.llm_model

    async def list_models(self, *, refresh: bool = False) -> dict[str, Any]:
        if self.settings.llm_provider == "scripted":
            return {
                "provider": "scripted",
                "default_model": self.default_model,
                "models": [
                    {
                        "id": self.default_model,
                        "owned_by": "enterprise-agent",
                        "created": None,
                        "description": "本地脚本模型，用于离线演示和测试",
                    }
                ],
                "source": "builtin",
                "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }

        if not refresh and self._cache and time.monotonic() - self._cached_at < self.cache_ttl_seconds:
            return self._cache

        async with self._lock:
            if (
                not refresh
                and self._cache
                and time.monotonic() - self._cached_at < self.cache_ttl_seconds
            ):
                return self._cache
            self._cache = await self._fetch_remote_models()
            self._cached_at = time.monotonic()
            return self._cache

    async def resolve(self, requested: str | None) -> str:
        model = (requested or "").strip() or self.default_model
        if model == self.default_model:
            return model

        catalog = await self.list_models()
        available = {item["id"] for item in catalog["models"]}
        if model not in available:
            raise ValidationError(
                f"模型 {model} 不在当前 AI 服务可用列表中，请刷新模型列表后重试"
            )
        return model

    async def _fetch_remote_models(self) -> dict[str, Any]:
        api_key = self.settings.llm_api_key
        if api_key is None or not api_key.get_secret_value().strip():
            raise ModelCatalogError("未配置 AGENT_LLM_API_KEY，无法读取 AI 服务模型列表")

        base_url = (self.settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    f"{base_url}/models",
                    headers={
                        "Authorization": f"Bearer {api_key.get_secret_value()}",
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError as exc:
            raise ModelCatalogError(
                "连接 AI 服务模型目录失败，请检查 AGENT_LLM_BASE_URL 和网络设置"
            ) from exc

        if response.status_code >= 400:
            raise ModelCatalogError(
                f"AI 服务模型目录返回 HTTP {response.status_code}，请检查 API Key 和模型服务地址"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise ModelCatalogError("AI 服务模型目录返回了无效的 JSON") from exc

        raw_models = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(raw_models, list):
            raise ModelCatalogError("AI 服务模型目录响应缺少 data 数组")

        models: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id") or "").strip()
            if not model_id or model_id in seen:
                continue
            seen.add(model_id)
            owned_by = item.get("owned_by")
            created = item.get("created")
            models.append(
                {
                    "id": model_id,
                    "owned_by": str(owned_by) if owned_by is not None else None,
                    "created": created if isinstance(created, int) else None,
                    "description": None,
                }
            )

        if not models:
            raise ModelCatalogError("AI 服务没有返回任何可用模型")

        models.sort(key=lambda item: item["id"].lower())
        return {
            "provider": self.settings.llm_provider,
            "default_model": self.default_model,
            "models": models,
            "source": "remote",
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
