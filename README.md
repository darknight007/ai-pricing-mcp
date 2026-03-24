# ScroogeAI MCP Server

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io) server that exposes ScroogeAI's AI monetization and pricing capabilities as tools any MCP-compatible AI agent can discover and call — Claude Code, Cursor, Kiro, and custom agents.

## What it does

Wraps the ScroogeAI microservices stack and exposes 14 MCP tools:

| Tool | Description |
|---|---|
| `preview_invoice` | Estimate cost for hypothetical usage |
| `ingest_metering_event` | Submit a usage metering event |
| `preview_customer_invoice` | Preview invoice for a customer |
| `get_active_pricing_config` | Get active pricing config for a product |
| `list_pricing_configs` | List pricing configurations |
| `calculate_cost_savings` | Calculate ROI and cost savings |
| `get_savings_summary` | Get a stored savings summary |
| `discover_savings_schema` | Discover savings benchmark parameters |
| `list_invoices` | List invoices |
| `get_invoice` | Get a specific invoice |
| `recommend_pricing` | Generate AI pricing recommendation |
| `submit_cost_analysis` | Submit async codebase cost analysis |
| `get_cost_analysis_status` | Poll cost analysis job status |
| `generate_invoice` | Generate an invoice for a customer |

## Transports

- **stdio** — for local agent integration (Claude Code, Cursor, Kiro). The agent spawns the MCP server as a subprocess.
- **HTTP/SSE** — for remote agent integration. Listens on port `8007`.

## Quick start (local with Claude Code / Cursor / Kiro)

Add to your `mcp.json`:

```json
{
  "mcpServers": {
    "scrooge": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "-e", "MCP_API_KEY=<your-scrooge-api-key>",
        "-e", "BILLING_SERVICE_URL=http://host.docker.internal:8002",
        "-e", "PRICING_SERVICE_URL=http://host.docker.internal:8001",
        "-e", "COST_SAVINGS_URL=http://host.docker.internal:8005",
        "-e", "COST_ANALYZER_URL=http://host.docker.internal:8006",
        "scroogeai/mcp-server:latest",
        "--transport", "stdio"
      ]
    }
  }
}
```

## Running as a service (HTTP mode)

```bash
docker run -p 8007:8007 \
  -e MCP_TRANSPORT=http \
  -e BILLING_SERVICE_URL=http://your-billing-service:8002 \
  -e PRICING_SERVICE_URL=http://your-pricing-service:8001 \
  -e COST_SAVINGS_URL=http://your-savings-service:8005 \
  -e COST_ANALYZER_URL=http://your-analyzer-service:8006 \
  -e MCP_DB_URL=postgresql://user:pass@host:5432/billing \
  -e REDIS_HOST=your-redis-host \
  scroogeai/mcp-server:latest
```

## Authentication

Two API key tiers:

- **Operator keys** — cross-tenant access for internal agents
- **Customer keys** — single-tenant, reuse your existing ScroogeAI platform API keys (no separate issuance needed)

Pass the key via:
- HTTP: `Authorization: Bearer <key>` header
- stdio: `_meta.api_key` field in the MCP message

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `MCP_TRANSPORT` | `http` | `stdio` or `http` |
| `MCP_HTTP_PORT` | `8007` | HTTP listen port |
| `MCP_DB_URL` | — | PostgreSQL URL for API key store |
| `BILLING_SERVICE_URL` | `http://localhost:8002` | Billing service |
| `PRICING_SERVICE_URL` | `http://localhost:8001` | Pricing service |
| `COST_SAVINGS_URL` | `http://localhost:8005` | Cost savings service |
| `COST_ANALYZER_URL` | `http://localhost:8006` | Cost analyzer service |
| `REDIS_HOST` | — | Redis host (enables Redis job store) |
| `REDIS_PORT` | `6379` | Redis port |
| `UPSTREAM_TIMEOUT` | `10` | Upstream HTTP timeout in seconds |

## Architecture

See [DESIGN.md](./DESIGN.md) for the full technical design including component diagrams, auth middleware flow, async job pattern, and correctness properties.

## Requirements

See [REQUIREMENTS.md](./REQUIREMENTS.md) for the full requirements specification.

## License

MIT
