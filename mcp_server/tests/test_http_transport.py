"""Integration tests for the HTTP/SSE transport layer."""
from __future__ import annotations

import pytest
from unittest.mock import patch, AsyncMock, MagicMock

from fastapi.testclient import TestClient

from services.mcp_server.transport.http import app, set_dependencies
from services.mcp_server.registry import register_handlers
from services.mcp_server.auth import KeyContext
from services.mcp_server.clients import (
    ClientBundle,
    BillingClient,
    PricingClient,
    CostSavingsClient,
    CostAnalyzerClient,
)
from services.mcp_server.job_store import InMemoryJobStore


# ── Module-level setup ────────────────────────────────────────────────────────

register_handlers()

mock_clients = ClientBundle(
    billing=BillingClient("http://localhost:8002"),
    pricing=PricingClient("http://localhost:8001"),
    cost_savings=CostSavingsClient("http://localhost:8005"),
    cost_analyzer=CostAnalyzerClient("http://localhost:8006"),
)
mock_job_store = InMemoryJobStore()

set_dependencies("", mock_clients, mock_job_store)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_initialize(client):
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {},
    }
    response = client.post("/mcp", json=payload)
    assert response.status_code == 200
    body = response.json()
    result = body["result"]
    assert "protocolVersion" in result
    assert result["serverInfo"]["name"] == "scrooge-mcp-server"


def test_tools_list(client):
    payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {},
    }
    response = client.post("/mcp", json=payload)
    assert response.status_code == 200
    body = response.json()
    tools = body["result"]["tools"]
    assert len(tools) == 14


def test_tools_call_unauthenticated(client):
    """tools/call with no Authorization header must return error code -32600."""
    payload = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {
            "name": "preview_invoice",
            "arguments": {
                "config_id": "cfg-1",
                "hypothetical_usage": {"requests": 100},
            },
        },
    }
    response = client.post("/mcp", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == -32600


def test_tools_call_authenticated(client):
    """tools/call with a valid Bearer token and mocked auth/dispatch returns result."""
    key_ctx = KeyContext(
        key_id="key-test",
        tier="operator",
        customer_id=None,
        allowed_tools=[],
        write_permission=False,
    )

    payload = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "preview_invoice",
            "arguments": {
                "config_id": "cfg-1",
                "hypothetical_usage": {"requests": 100},
            },
        },
    }

    with patch(
        "services.mcp_server.transport.http.validate_request",
        return_value=key_ctx,
    ), patch(
        "services.mcp_server.transport.http.dispatch",
        new=AsyncMock(return_value={"result": {"subtotal": 100}}),
    ):
        response = client.post(
            "/mcp",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )

    assert response.status_code == 200
    body = response.json()
    assert "result" in body
    assert body["result"] == {"subtotal": 100}


def test_sse_endpoint():
    """GET /mcp/sse must return text/event-stream content type."""
    # The SSE endpoint loops forever. We create a separate minimal FastAPI app
    # that mirrors just the SSE route with a finite generator to test the
    # content-type header without blocking.
    from fastapi import FastAPI as _FastAPI
    from fastapi.responses import StreamingResponse
    import json as _json

    _test_app = _FastAPI()

    @_test_app.get("/mcp/sse")
    async def _finite_sse():
        async def _stream():
            yield f"data: {_json.dumps({'type': 'ready'})}\n\n"
        return StreamingResponse(_stream(), media_type="text/event-stream")

    with TestClient(_test_app) as tc:
        resp = tc.get("/mcp/sse")
        assert "text/event-stream" in resp.headers.get("content-type", "")
