from __future__ import annotations

from dataclasses import dataclass, field

from .auth import MissingCredentials, InvalidCredentials, NotAuthorized
from .clients import UpstreamError


@dataclass
class McpError:
    code: int
    message: str
    data: dict | None = None


def to_mcp_error_response(exc: Exception) -> dict:
    """Map an exception to an MCP JSON-RPC error response dict."""
    if isinstance(exc, MissingCredentials):
        error = McpError(code=-32600, message="Missing credentials")
    elif isinstance(exc, InvalidCredentials):
        error = McpError(code=-32600, message="Invalid credentials")
    elif isinstance(exc, NotAuthorized):
        error = McpError(code=-32600, message="Not authorized")
    elif isinstance(exc, UpstreamError):
        if 400 <= exc.status_code < 500:
            error = McpError(
                code=-32602,
                message=f"Upstream error: {exc.message}",
                data={"upstream_status_code": exc.status_code},
            )
        elif exc.status_code == 504:
            error = McpError(code=-32603, message="Upstream service timed out")
        else:
            error = McpError(code=-32603, message="Upstream service error")
    elif isinstance(exc, KeyError):
        error = McpError(code=-32601, message="Method not found")
    else:
        error = McpError(code=-32603, message="Internal error")

    result: dict = {"code": error.code, "message": error.message}
    if error.data is not None:
        result["data"] = error.data

    return {"error": result}
