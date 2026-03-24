from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import psycopg

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"


@dataclass
class McpApiKey:
    key_id: str
    key_hash: str
    tier: str
    customer_id: str | None
    allowed_tools: list[str]
    write_permission: bool
    description: str


def init_db(db_url: str) -> None:
    """Run the mcp_api_keys migration SQL against the given database URL."""
    migration_path = _MIGRATIONS_DIR / "001_create_mcp_api_keys.sql"
    sql = migration_path.read_text()
    with psycopg.connect(db_url) as conn:
        conn.execute(sql)
        conn.commit()


def lookup_key(key_hash: str, db_url: str) -> McpApiKey | None:
    """Return the McpApiKey for the given hash if it exists and is not revoked."""
    query = """
        SELECT key_id, key_hash, tier, customer_id, allowed_tools,
               write_permission, description
        FROM mcp_api_keys
        WHERE key_hash = %s AND revoked_at IS NULL
    """
    with psycopg.connect(db_url) as conn:
        row = conn.execute(query, (key_hash,)).fetchone()

    if row is None:
        return None

    key_id, kh, tier, customer_id, allowed_tools_raw, write_permission, description = row

    # allowed_tools may come back as a list (psycopg JSONB) or as a JSON string
    if isinstance(allowed_tools_raw, str):
        allowed_tools = json.loads(allowed_tools_raw)
    else:
        allowed_tools = allowed_tools_raw or []

    return McpApiKey(
        key_id=key_id,
        key_hash=kh,
        tier=tier,
        customer_id=customer_id,
        allowed_tools=allowed_tools,
        write_permission=write_permission,
        description=description,
    )
