"""HTTP/SSE transport — FastAPI app exposing MCP over HTTP."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, Request, Header
from fastapi.responses import StreamingResponse, JSONResponse

from ..registry import get_tool_manifest
from ..auth import validate_request, MissingCredentials, InvalidCredentials, NotAuthorized
from ..router import dispatch
from ..audit import emit_audit, redact_params, AuditEntry
from ..errors import to_mcp_error_response

app = FastAPI()

# Set at startup by main.py via set_dependencies()
_db_url: str = ""
_clients = None
_job_store = None


def set_dependencies(db_url: str, clients, job_store) -> None:
    """Wire runtime dependencies into the HTTP transport module."""
    global _db_url, _clients, _job_store
    _db_url = db_url
    _clients = clients
    _job_store = job_store


# ── Health check ─────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


# ── MCP endpoint ─────────────────────────────────────────────────────────────

@app.post("/mcp")
async def mcp_endpoint(request: Request, authorization: Optional[str] = Header(default=None)):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            status_code=400,
        )

    msg_id = body.get("id")
    method = body.get("method", "")

    # ── initialize ────────────────────────────────────────────────────────
    if method == "initialize":
        return JSONResponse({
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "scrooge-mcp-server", "version": "1.0.0"},
            },
        })

    # ── tools/list ────────────────────────────────────────────────────────
    if method == "tools/list":
        return JSONResponse({
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {"tools": get_tool_manifest()},
        })

    # ── tools/call ────────────────────────────────────────────────────────
    if method == "tools/call":
        params = body.get("params", {})
        tool_name = params.get("name", "")
        tool_params = params.get("arguments", {})

        # Extract API key from Authorization header
        raw_key: Optional[str] = None
        if authorization and authorization.startswith("Bearer "):
            raw_key = authorization[len("Bearer "):]

        t_start = datetime.now(timezone.utc)
        ctx = None
        response_status = "ok"
        upstream_status_code = None

        try:
            ctx = validate_request(raw_key, tool_name, _db_url)
            result_envelope = await dispatch(tool_name, tool_params, ctx, _clients, _job_store)
            if "error" in result_envelope:
                response_status = "upstream_error"
            response_body = {"jsonrpc": "2.0", "id": msg_id, **result_envelope}

        except (MissingCredentials, InvalidCredentials, NotAuthorized) as exc:
            response_status = "auth_error"
            err_dict = to_mcp_error_response(exc)
            response_body = {"jsonrpc": "2.0", "id": msg_id, **err_dict}

        except Exception as exc:
            response_status = "upstream_error"
            response_body = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32603, "message": "Internal error"},
            }

        finally:
            duration_ms = int(
                (datetime.now(timezone.utc) - t_start).total_seconds() * 1000
            )
            emit_audit(AuditEntry(
                timestamp=t_start.isoformat(),
                key_id=ctx.key_id if ctx else "",
                tier=ctx.tier if ctx else "",
                tool_name=tool_name,
                customer_id=ctx.customer_id if ctx else None,
                params_redacted=redact_params(tool_params),
                response_status=response_status,
                upstream_status_code=upstream_status_code,
                duration_ms=duration_ms,
            ))

        return JSONResponse(response_body)

    # ── unknown method ────────────────────────────────────────────────────
    return JSONResponse({
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": "Method not found"},
    })


# ── SSE endpoint ─────────────────────────────────────────────────────────────

@app.get("/mcp/sse")
async def mcp_sse():
    async def event_stream():
        yield f"data: {json.dumps({'type': 'ready'})}\n\n"
        while True:
            await asyncio.sleep(30)
            yield f"data: {json.dumps({'type': 'ping'})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
