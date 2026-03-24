import argparse
import asyncio
import uvicorn
from .config import load_config
from .db import init_db
from .clients import BillingClient, PricingClient, CostSavingsClient, CostAnalyzerClient, ClientBundle
from .job_store import get_job_store
from .registry import register_handlers


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--transport", choices=["stdio", "http"], default=None)
    args = parser.parse_args()

    cfg = load_config()
    transport = args.transport or cfg.transport

    # Wire handlers into registry
    register_handlers()

    # Init DB (skip if no db_url configured)
    if cfg.db_url:
        init_db(cfg.db_url)

    # Build clients
    clients = ClientBundle(
        billing=BillingClient(cfg.billing_url, cfg.upstream_timeout),
        pricing=PricingClient(cfg.pricing_url, cfg.upstream_timeout),
        cost_savings=CostSavingsClient(cfg.cost_savings_url, cfg.upstream_timeout),
        cost_analyzer=CostAnalyzerClient(cfg.cost_analyzer_url, cfg.upstream_timeout),
    )

    job_store = get_job_store(cfg.redis_url)

    if transport == "stdio":
        from .transport.stdio import run
        asyncio.run(run(cfg.db_url, clients, job_store))
    else:
        from .transport.http import app, set_dependencies
        set_dependencies(cfg.db_url, clients, job_store)
        uvicorn.run(app, host="0.0.0.0", port=cfg.http_port)


if __name__ == "__main__":
    main()
