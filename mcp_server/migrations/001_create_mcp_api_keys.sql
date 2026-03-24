CREATE TABLE IF NOT EXISTS mcp_api_keys (
    key_id      TEXT PRIMARY KEY DEFAULT gen_random_uuid()::TEXT,
    key_hash    TEXT UNIQUE NOT NULL,
    tier        TEXT NOT NULL CHECK (tier IN ('operator', 'customer')),
    customer_id TEXT,
    allowed_tools JSONB NOT NULL DEFAULT '[]',
    write_permission BOOLEAN NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at  TIMESTAMPTZ,
    description TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_mcp_api_keys_key_hash ON mcp_api_keys(key_hash);
