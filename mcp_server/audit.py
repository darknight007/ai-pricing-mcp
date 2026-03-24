from __future__ import annotations

import dataclasses
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class AuditEntry:
    timestamp: str          # ISO8601
    key_id: str
    tier: str
    tool_name: str
    customer_id: str | None
    params_redacted: dict
    response_status: str    # "ok" | "auth_error" | "upstream_error" | "timeout"
    upstream_status_code: int | None
    duration_ms: int


_SENSITIVE_KEY_RE = re.compile(r"secret|key|token|password", re.IGNORECASE)


def redact_params(params: dict) -> dict:
    """Recursively walk params and replace sensitive values with '***'.

    Returns a new dict; the original is never mutated.
    """
    result = {}
    for k, v in params.items():
        if _SENSITIVE_KEY_RE.search(k):
            result[k] = "***"
        elif isinstance(v, dict):
            result[k] = redact_params(v)
        else:
            result[k] = v
    return result


def emit_audit(entry: AuditEntry) -> None:
    """Serialize entry to a JSON line and write it to stderr. Never raises."""
    try:
        line = json.dumps(dataclasses.asdict(entry))
        sys.stderr.write(line + "\n")
    except Exception:
        pass
