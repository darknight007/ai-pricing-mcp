"""Integration tests for the stdio transport layer."""
from __future__ import annotations

import asyncio
import io
import json
import sys
from unittest.mock import patch, AsyncMock

import pytest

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
import services.mcp_server.transport.stdio as stdio_transport


# ── Module-level setup ────────────────────────────────────────────────────────

register_handlers()

_mock_clients = ClientBundle(
    billing=BillingClient("http://localhost:8002"),
    pricing=PricingClient("http://localhost:8001"),
    cost_savings=CostSavingsClient("http://localhost:8005"),
    cost_analyzer=CostAnalyzerClient("http://localhost:8006"),
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _run_stdio(messages: list[dict]) -> list[dict]:
    """Feed *messages* to the stdio transport and return parsed response objects."""
    lines = "\n".join(json.dumps(m) for m in messages) + "\n"
    stdin_mock = io.StringIO(lines)
    stdout_mock = io.StringIO()

    job_store = InMemoryJobStore()

    with patch.object(sys, "stdin", stdin_mock), patch.object(sys, "stdout", stdout_mock):
        asyncio.run(stdio_transport.run("", _mock_clients, job_store))

    stdout_mock.seek(0)
    responses = []
    for line in stdout_mock.readlines():
        line = line.strip()
        if line:
            responses.append(json.loads(line))
    return responses


def _run_stdio_patched(messages: list[dict], patches: dict) -> list[dict]:
    """Like _run_stdio but applies additional unittest.mock patches."""
    lines = "\n".join(json.dumps(m) for m in messages) + "\n"
    stdin_mock = io.StringIO(lines)
    stdout_mock = io.StringIO()

    job_store = InMemoryJobStore()

    ctx_managers = []
    for target, mock_obj in patches.items():
        ctx_managers.append(patch(target, mock_obj))

    with patch.object(sys, "stdin", stdin_mock), patch.object(sys, "stdout", stdout_mock):
        # Enter all patch context managers
        active = [cm.__enter__() for cm in ctx_managers]
        try:
            asyncio.run(stdio_transport.run("", _mock_clients, job_store))
        finally:
            for cm in ctx_managers:
                cm.__exit__(None, None, None)

    stdout_mock.seek(0)
    responses = []
    for line in stdout_mock.readlines():
        line = line.strip()
        if line:
            responses.append(json.loads(line))
    return responses


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_initialize_response():
    """initialize must return result.protocolVersion."""
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}]
    responses = _run_stdio(messages)
    assert len(responses) == 1
    resp = responses[0]
    assert "result" in resp
    assert "protocolVersion" in resp["result"]


def test_tools_list_response():
    """tools/list must return 14 tools."""
    messages = [{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}]
    responses = _run_stdio(messages)
    assert len(responses) == 1
    resp = responses[0]
    assert "result" in resp
    tools = resp["result"]["tools"]
    assert len(tools) == 14


def test_tools_call_missing_key():
    """tools/call with no _meta.api_key must return error.code == -32600."""
    messages = [
        {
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
    ]
    responses = _run_stdio(messages)
    assert len(responses) == 1
    resp = responses[0]
    assert "error" in resp
    assert resp["error"]["code"] == -32600


def test_tools_call_success():
    """tools/call with valid _meta.api_key and mocked auth/dispatch returns result."""
    key_ctx = KeyContext(
        key_id="key-test",
        tier="operator",
        customer_id=None,
        allowed_tools=[],
        write_permission=False,
    )

    messages = [
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "preview_invoice",
                "_meta": {"api_key": "test-key"},
                "arguments": {
                    "config_id": "cfg-1",
                    "hypothetical_usage": {"requests": 100},
                },
            },
        }
    ]

    patches = {
        "services.mcp_server.transport.stdio.validate_request": lambda *a, **kw: key_ctx,
        "services.mcp_server.transport.stdio.dispatch": AsyncMock(
            return_value={"result": {"subtotal": 50}}
        ),
    }

    responses = _run_stdio_patched(messages, patches)
    assert len(responses) == 1
    resp = responses[0]
    assert "result" in resp
    assert resp["result"] == {"subtotal": 50}
