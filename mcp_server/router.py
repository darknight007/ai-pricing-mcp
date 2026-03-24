from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

from .auth import KeyContext
from .clients import ClientBundle, UpstreamError
from .errors import to_mcp_error_response
from .job_store import JobStore
from .registry import TOOL_REGISTRY


class SerializationError(Exception):
    pass


def serialize_safe(obj: Any) -> Any:
    """Recursively convert non-JSON-serializable types to JSON-safe equivalents."""
    if isinstance(obj, dict):
        return {k: serialize_safe(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_safe(v) for v in obj]
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    else:
        return str(obj)


async def dispatch(
    tool_name: str,
    params: dict,
    ctx: KeyContext,
    clients: ClientBundle,
    job_store: JobStore,
) -> dict:
    """Dispatch a tool call to the appropriate handler and return an MCP result envelope."""
    try:
        tool_def = TOOL_REGISTRY[tool_name]  # raises KeyError if not found

        # Call handler — cost_analyzer handlers need job_store
        if tool_name in ("submit_cost_analysis", "get_cost_analysis_status"):
            result = await tool_def.handler(params, ctx, clients, job_store)
        else:
            result = await tool_def.handler(params, ctx, clients)

        safe_result = serialize_safe(result)
        return {"result": safe_result}

    except KeyError as e:
        return to_mcp_error_response(e)
    except UpstreamError as e:
        return to_mcp_error_response(e)
    except ValueError as e:
        # e.g. empty context validation
        from .errors import McpError
        return {"error": {"code": -32602, "message": str(e)}}
    except Exception as e:
        return to_mcp_error_response(e)
