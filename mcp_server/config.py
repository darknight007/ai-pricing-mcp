import os
from dataclasses import dataclass


@dataclass
class Config:
    transport: str          # "stdio" or "http"
    http_port: int
    db_url: str
    billing_url: str
    pricing_url: str
    cost_savings_url: str
    cost_analyzer_url: str
    redis_url: str | None
    upstream_timeout: float


def load_config() -> Config:
    redis_host = os.getenv("REDIS_HOST")
    redis_port = os.getenv("REDIS_PORT", "6379")
    redis_url = f"redis://{redis_host}:{redis_port}" if redis_host else None
    return Config(
        transport=os.getenv("MCP_TRANSPORT", "http"),
        http_port=int(os.getenv("MCP_HTTP_PORT", "8007")),
        db_url=os.getenv("MCP_DB_URL", ""),
        billing_url=os.getenv("BILLING_SERVICE_URL", "http://localhost:8002"),
        pricing_url=os.getenv("PRICING_SERVICE_URL", "http://localhost:8001"),
        cost_savings_url=os.getenv("COST_SAVINGS_URL", "http://localhost:8005"),
        cost_analyzer_url=os.getenv("COST_ANALYZER_URL", "http://localhost:8006"),
        redis_url=redis_url,
        upstream_timeout=float(os.getenv("UPSTREAM_TIMEOUT", "10")),
    )
