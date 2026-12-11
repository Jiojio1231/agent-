from __future__ import annotations

from typing import ClassVar

import pytest

from enterprise_agent.core.config import Settings
from enterprise_agent.core.errors import ValidationError
from enterprise_agent.services.model_catalog import ModelCatalog


class FakeResponse:
    status_code = 200

    @staticmethod
    def json() -> dict:
        return {
            "data": [
                {"id": "model-z", "owned_by": "vendor-z", "created": 2},
                {"id": "model-a", "owned_by": "vendor-a", "created": 1},
                {"id": "model-a", "owned_by": "duplicate"},
            ]
        }


class FakeAsyncClient:
    requests: ClassVar[list[tuple[str, dict]]] = []

    def __init__(self, *, timeout: float) -> None:
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def get(self, url: str, *, headers: dict):
        self.requests.append((url, headers))
        return FakeResponse()


@pytest.fixture
def remote_settings(tmp_path):
    return Settings(
        checkpointer="memory",
        data_dir=tmp_path,
        llm_provider="openai",
        llm_model="model-default",
        llm_base_url="https://models.example/v1/",
        llm_api_key="test-secret",
        _env_file=None,
    )


async def test_remote_model_catalog_is_discovered_sorted_and_cached(
    remote_settings, monkeypatch
):
    FakeAsyncClient.requests.clear()
    monkeypatch.setattr(
        "enterprise_agent.services.model_catalog.httpx.AsyncClient",
        FakeAsyncClient,
    )
    catalog = ModelCatalog(remote_settings)

    first = await catalog.list_models()
    assert [item["id"] for item in first["models"]] == ["model-a", "model-z"]
    assert first["source"] == "remote"
    assert first["default_model"] == "model-default"
    assert FakeAsyncClient.requests == [
        (
            "https://models.example/v1/models",
            {
                "Authorization": "Bearer test-secret",
                "Accept": "application/json",
            },
        )
    ]

    second = await catalog.list_models()
    assert second == first
    assert len(FakeAsyncClient.requests) == 1


async def test_non_catalog_model_is_rejected(remote_settings, monkeypatch):
    monkeypatch.setattr(
        "enterprise_agent.services.model_catalog.httpx.AsyncClient",
        FakeAsyncClient,
    )
    catalog = ModelCatalog(remote_settings)
    with pytest.raises(ValidationError):
        await catalog.resolve("unexpected-model")
