from __future__ import annotations

import hashlib
from dataclasses import dataclass

from . import db


@dataclass
class KeyContext:
    key_id: str
    tier: str  # "operator" or "customer"
    customer_id: str | None  # None for operator keys
    allowed_tools: list[str]
    write_permission: bool


class MissingCredentials(Exception):
    pass


class InvalidCredentials(Exception):
    pass


class NotAuthorized(Exception):
    pass


# Tools that require write_permission = True on the API key
WRITE_TOOLS: set[str] = {"generate_invoice"}


def hash_key(raw_key: str) -> str:
    """Return the SHA-256 hex digest of the raw key."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def validate_request(raw_key: str | None, tool_name: str, db_url: str) -> KeyContext:
    """Validate an inbound MCP request and return a KeyContext on success.

    Raises:
        MissingCredentials: if raw_key is None or empty.
        InvalidCredentials: if the key hash is not found in the key store.
        NotAuthorized: if the key is not permitted to call tool_name.
    """
    if not raw_key:
        raise MissingCredentials("Missing credentials")

    key_hash = hash_key(raw_key)
    key = db.lookup_key(key_hash, db_url)

    if key is None:
        raise InvalidCredentials("Invalid credentials")

    # Tool allowlist check — an empty list on an operator key means all tools allowed.
    if key.allowed_tools and tool_name not in key.allowed_tools:
        raise NotAuthorized("Not authorized")

    # Write gate — only keys with write_permission may call write tools.
    if tool_name in WRITE_TOOLS and not key.write_permission:
        raise NotAuthorized("Not authorized")

    return KeyContext(
        key_id=key.key_id,
        tier=key.tier,
        customer_id=key.customer_id,
        allowed_tools=key.allowed_tools,
        write_permission=key.write_permission,
    )
