"""stdio transport — reads newline-delimited JSON from stdin, writes to stdout.
All logging goes to stderr only.
"""
from __future__ import annotations

import sys
import json
import asyncio
from datetime import datetime, timezone

from ..registry import get_tool_manifest
from ..auth import validate_request, MissingCredentials, InvalidCredentials, NotAuthorized
from ..router import dispatch
from ..audit import emit_audit, redact_params, AuditEntry
from ..clients import ClientBundle
from ..job_store import JobStore
from ..errors import to_mcp_error_response


def _write(msg: dict) -> None:
    """Write a single JSON-RPC message to stdout followed by a newline."""
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def _log(text: str) -> None:
    sys.stderr.write(text + "\n")
    sys.stderr.flush()


async def run(db_url: str, clients: ClientBundle, job_store: JobStore) -> None:
    """Main stdio transport loop."""
    loop = asyncio.get_event_loop()

    while True:
        # Read a line from stdin (blocking — run in executor to avoid blocking event loop)
        try:
            line = await loop.run_in_executor(None, sys.stdin.readline)
        except Exception as exc:
            _log(f"[stdio] stdin read error: {exc}")
            break

        if not line:
            # EOF
            break

        line = line.strip()
        if not line:
            continue

        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            _log(f"[stdio] JSON parse error: {exc}")
            _write({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            })
            continue

        msg_id = msg.get("id")
        method = msg.get("method", "")

        # ── initialize ──────────────────────────────────────────────────────
        if method == "initialize":
            _write({
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "scrooge-mcp-server", "version": "1.0.0"},
                },
            })
            continue

        # ── tools/list ───────────────────────────────────────────────────────
        if method == "tools/list":
            _write({
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"tools": get_tool_manifest()},
            })
            continue

        # ── tools/call ───────────────────────────────────────────────────────
        if method == "tools/call":
            params = msg.get("params", {})
            tool_name = params.get("name", "")
            tool_params = params.get("arguments", {})

            # Extract API key from _meta (two possible locations)
            raw_key = (
                params.get("_meta", {}).get("api_key")
                or msg.get("_meta", {}).get("api_key")
            )

            t_start = datetime.now(timezone.utc)
            ctx = None
            response_status = "ok"
            upstream_status_code = None

            try:
                ctx = validate_request(raw_key, tool_name, db_url)
                result_envelope = await dispatch(tool_name, tool_params, ctx, clients, job_store)
                if "error" in result_envelope:
                    response_status = "upstream_error"
                response = {"jsonrpc": "2.0", "id": msg_id, **result_envelope}

            except (MissingCredentials, InvalidCredentials, NotAuthorized) as exc:
                response_status = "auth_error"
                err_dict = to_mcp_error_response(exc)
                response = {"jsonrpc": "2.0", "id": msg_id, **err_dict}

            except Exception as exc:
                response_status = "upstream_error"
                _log(f"[stdio] unexpected error: {exc}")
                response = {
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

            _write(response)
            continue

        # ── unknown method ───────────────────────────────────────────────────
        _write({
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": "Method not found"},
        })
