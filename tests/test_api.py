import copy

import pytest
from fastapi.testclient import TestClient

from enterprise_agent.core.config import Settings
from enterprise_agent.main import create_app
from enterprise_agent.tools import orders

HEADERS = {"X-API-Key": "demo-key", "X-Tenant-Id": "demo-tenant"}


@pytest.fixture(autouse=True)
def isolate_order_fixtures():
    snapshot = copy.deepcopy(orders.ORDERS)
    yield
    orders.ORDERS.clear()
    orders.ORDERS.update(snapshot)


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        checkpointer="sqlite",
        data_dir=tmp_path,
        environment="test",
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def test_health_is_public(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_requires_api_key(client):
    response = client.post("/api/v1/chat", json={"message": "你好"})
    assert response.status_code == 401
    payload = response.json()
    assert payload["error"]["code"] == "unauthorized"
    assert payload["request_id"]


def test_frontend_cors_allows_configured_browser_and_rejects_unlisted_origin(tmp_path):
    settings = Settings(
        checkpointer="memory",
        data_dir=tmp_path,
        environment="test",
        cors_origins="http://localhost:5174, http://127.0.0.1:5174",
        _env_file=None,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        headers = {
            "Origin": "http://localhost:5174",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-api-key,x-tenant-id",
        }
        allowed = test_client.options("/api/v1/chat", headers=headers)
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:5174"
        assert "X-API-Key" in allowed.headers["access-control-allow-headers"]

        denied = test_client.options(
            "/api/v1/chat",
            headers={**headers, "Origin": "https://untrusted.example"},
        )
        assert denied.status_code == 400
        assert "access-control-allow-origin" not in denied.headers


def test_chat_general_answer(client):
    response = client.post("/api/v1/chat", json={"message": "你好"}, headers=HEADERS)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["model"] == "scripted"
    assert payload["intent"] == "general"
    assert payload["thread_id"].startswith("thr_")
    assert "企业智能助手" in payload["final_answer"]


def test_model_catalog_and_selected_model(client):
    catalog = client.get("/api/v1/models", headers=HEADERS)
    assert catalog.status_code == 200, catalog.text
    payload = catalog.json()
    assert payload["provider"] == "scripted"
    assert payload["default_model"] == "scripted"
    assert payload["source"] == "builtin"
    assert [item["id"] for item in payload["models"]] == ["scripted"]

    response = client.post(
        "/api/v1/chat",
        json={"message": "你好", "model": "scripted"},
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
    assert response.json()["model"] == "scripted"


def test_unknown_model_is_rejected(client):
    response = client.post(
        "/api/v1/chat",
        json={"message": "你好", "model": "not-in-catalog"},
        headers=HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_knowledge_question_keeps_citations(client):
    response = client.post(
        "/api/v1/chat", json={"message": "年假有几天？"}, headers=HEADERS
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["intent"] == "knowledge"
    assert payload["citations"]
    assert "年假" in payload["final_answer"]


def test_sse_stream_has_node_and_final_events(client):
    with client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={"message": "帮我查 ORD-1003"},
        headers=HEADERS,
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())
    assert "event: start" in body
    assert "event: node" in body
    assert "event: final" in body
    assert "event: done" in body
    assert "ORD-1003" in body


def test_refund_interrupt_approval_and_history(client):
    first = client.post(
        "/api/v1/chat",
        json={"message": "ORD-1001 我要退款", "thread_id": "http-refund"},
        headers=HEADERS,
    )
    assert first.status_code == 200, first.text
    payload = first.json()
    assert payload["interrupt"]["type"] == "approval_required"
    assert payload["final_answer"] == ""

    history = client.get("/api/v1/threads/http-refund", headers=HEADERS)
    assert history.status_code == 200
    assert history.json()["pending_action"]["tool"] == "refund_order"
    assert history.json()["next"]

    approved = client.post(
        "/api/v1/threads/http-refund/approval",
        json={"decision": "approve", "comment": "财务确认"},
        headers=HEADERS,
    )
    assert approved.status_code == 200, approved.text
    assert "退款已受理" in approved.json()["final_answer"]
    assert approved.json()["interrupt"] is None


def test_approval_rejects_thread_without_interrupt(client):
    client.post(
        "/api/v1/chat", json={"message": "你好", "thread_id": "no-approval"}, headers=HEADERS
    )
    response = client.post(
        "/api/v1/threads/no-approval/approval",
        json={"decision": "approve"},
        headers=HEADERS,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_unknown_thread_is_404(client):
    response = client.get("/api/v1/threads/does-not-exist", headers=HEADERS)
    assert response.status_code == 404
def test_owner_key_is_allowed_and_admin(client):
    admin_headers = {"X-API-Key": "admin-key", "X-Tenant-Id": "demo-tenant"}
    whoami = client.get("/api/v1/whoami", headers=admin_headers)
    assert whoami.status_code == 200
    assert "admin" in whoami.json()["roles"]

    tools = client.get("/api/v1/admin/tools", headers=admin_headers)
    assert tools.status_code == 200
    assert {item["name"] for item in tools.json()["tools"]} >= {"refund_order", "get_order"}

    denied = client.get("/api/v1/admin/tools", headers=HEADERS)
    assert denied.status_code == 403
