# Design Document: ScroogeAI MCP Server

## Overview

The ScroogeAI MCP Server is a new service that wraps the existing ScroogeAI microservices stack and exposes their capabilities as MCP (Model Context Protocol) tools. It acts as a protocol translation layer: inbound MCP messages from AI agents are validated, authorized, and routed to the appropriate upstream HTTP service, then the response is serialized back into an MCP-compliant reply.

The server supports two transport modes:
- **stdio** — for local agent integration (Claude Code, Cursor, Kiro). The agent process spawns the MCP server as a subprocess and communicates over stdin/stdout.
- **HTTP/SSE** — for remote agent integration. The server listens on a configurable port and uses Server-Sent Events for streaming responses.

Both transports share the same tool registry, auth middleware, and routing logic. Only the I/O layer differs.

Key design decisions:
1. The MCP server is a thin proxy — it does not own any business logic or data. All computation lives in the upstream services.
2. API key validation is done entirely within the MCP server; upstream services are called with internal service credentials.
3. The async Cost Analyzer job pattern is handled by the MCP server maintaining a lightweight job state store (Redis or in-memory for local mode), so polling calls never hit the upstream service.
4. The `generate_invoice` tool is gated behind an explicit write-permission flag on the API key record.

---

## Architecture

```mermaid
graph TD
    subgraph "Agent Consumers"
        CC["Claude Code / Cursor / Kiro\n(stdio)"]
        RA["Remote Agent\n(HTTP/SSE)"]
    end

    subgraph "MCP Server :8007"
        TL["Transport Layer\n(stdio | HTTP/SSE)"]
        AM["Auth Middleware\n(key validation, tier, scopes)"]
        TR["Tool Router\n(tool registry + dispatch)"]
        SC["Service Clients\n(HTTP, 10s timeout)"]
        JS["Job State Store\n(Redis / in-memory)"]
    end

    subgraph "Upstream Services"
        BS["Billing Service :8002"]
        PS["Pricing Service :8001"]
        CS["Cost Savings Service :8005"]
        CA["Cost Analyzer :8006"]
    end

    subgraph "Infrastructure"
        RD["Redis :6379"]
        PG["PostgreSQL :5433"]
    end

    CC -->|"MCP over stdio"| TL
    RA -->|"MCP over HTTP/SSE"| TL
    TL --> AM
    AM --> TR
    TR --> SC
    TR <--> JS
    SC --> BS
    SC --> PS
    SC --> CS
    SC --> CA
    JS <--> RD
    BS --> PG
    PS --> PG
```

### Request Lifecycle

```mermaid
sequenceDiagram
    participant Agent
    participant Transport
    participant AuthMiddleware
    participant ToolRouter
    participant ServiceClient
    participant UpstreamService

    Agent->>Transport: MCP tools/call { name, params, api_key }
    Transport->>AuthMiddleware: validate(api_key, tool_name)
    AuthMiddleware-->>Transport: 401/403 if invalid
    AuthMiddleware->>ToolRouter: dispatch(tool_name, params, key_context)
    ToolRouter->>ServiceClient: HTTP POST/GET upstream endpoint
    ServiceClient->>UpstreamService: request (10s timeout)
    UpstreamService-->>ServiceClient: HTTP response
    ServiceClient-->>ToolRouter: parsed response or error
    ToolRouter-->>Transport: MCP result or MCP error
    Transport-->>Agent: MCP response
```

---

## Components and Interfaces

### Transport Layer

Responsible for reading/writing MCP protocol messages. Implemented as two adapters behind a common interface:

```
interface McpTransport:
    read_message() -> McpRequest
    write_message(response: McpResponse) -> void
    close() -> void

StdioTransport implements McpTransport
HttpSseTransport implements McpTransport
```

The transport layer handles the MCP `initialize` handshake and routes `tools/list` and `tools/call` messages to the appropriate handlers.

**HTTP/SSE transport** listens on port `8007` (configurable via `MCP_HTTP_PORT`). It exposes:
- `POST /mcp` — for `initialize` and `tools/call`
- `GET /mcp/sse` — SSE stream for server-initiated messages
- `GET /health` — health check

**stdio transport** is activated when the server is launched with `--transport stdio`. It reads newline-delimited JSON from stdin and writes to stdout.

### Auth Middleware

Validates every inbound request before it reaches the tool router.

Responsibilities:
1. Extract the API key from the `Authorization: Bearer <key>` header (HTTP) or the `_meta.api_key` field in the MCP message (stdio).
2. Look up the key in the API key store (PostgreSQL table `mcp_api_keys`).
3. Determine the key tier (`operator` or `customer`).
4. Check that the requested tool is in the key's `allowed_tools` set.
5. For `customer` keys, extract and attach the `customer_id` to the request context.
6. For write operations (`generate_invoice`), verify the key has `write_permission = true`.
7. Emit an audit log entry regardless of outcome.

The middleware attaches a `KeyContext` object to the request:

```
KeyContext:
    key_id: str
    tier: "operator" | "customer"
    customer_id: str | None   # None for operator keys
    allowed_tools: set[str]
    write_permission: bool
```

### Tool Registry

A static registry mapping tool names to their JSON Schema definitions and handler functions. Populated at startup.

```
ToolDefinition:
    name: str
    description: str
    input_schema: JsonSchema
    handler: Callable[[params, KeyContext], McpResult]
    requires_write: bool = False
```

The `tools/list` handler returns all `ToolDefinition` entries as MCP tool manifests.

### Tool Router

Dispatches `tools/call` requests to the correct handler based on `tool_name`. Applies tenant scoping for customer keys (injects `customer_id` into upstream requests where required). Catches upstream errors and converts them to MCP error objects.

### Service Clients

One HTTP client per upstream service, sharing a common base:

```
class ServiceClient:
    base_url: str
    timeout: 10s
    get(path, params) -> dict
    post(path, body) -> dict
```

Clients:
- `BillingClient` → `http://billing-service:8002`
- `PricingClient` → `http://pricing-service:8001`
- `CostSavingsClient` → `http://cost-savings-backend:8005`
- `CostAnalyzerClient` → `http://cost-analyzer-service:8006`

All clients raise a `UpstreamError(status_code, message)` on non-2xx responses or timeout.

### Job State Store

Manages the lifecycle of async Cost Analyzer scan jobs. Backed by Redis when available, falling back to an in-process dict for local/stdio mode.

```
JobState:
    job_id: str
    customer_id: str
    upstream_scan_id: str
    status: "pending" | "running" | "completed" | "failed"
    failure_reason: str | None
    report: CostReport | None
    created_at: datetime
    updated_at: datetime
```

On `submit_cost_analysis`: create a `JobState` with `status=pending`, call the Cost Analyzer `/analyze` endpoint, store the returned `scan_id` as `upstream_scan_id`.

On `get_cost_analysis_status`: look up `JobState` by `job_id`. If `status` is not terminal, call Cost Analyzer `/status/{upstream_scan_id}` to refresh. If completed, fetch the report from `/report/{upstream_scan_id}` and cache it in `JobState`.

---

## Tool-to-Service Routing Table

| # | MCP Tool Name | Upstream Service | Upstream Endpoint | HTTP Method | Write? |
|---|---|---|---|---|---|
| 1 | `preview_invoice` | Pricing Service | `/pricing/preview` | POST | No |
| 2 | `ingest_metering_event` | Billing Service | `/meter/events` | POST | No |
| 3 | `preview_customer_invoice` | Billing Service | `/billing/invoices/preview` | POST | No |
| 4 | `get_active_pricing_config` | Pricing Service | `/pricing/configs/{product_id}/active` | GET | No |
| 5 | `list_pricing_configs` | Pricing Service | `/pricing/configs` | GET | No |
| 6 | `calculate_cost_savings` | Cost Savings Service | `/savings/calculate_interactive` | POST | No |
| 7 | `get_savings_summary` | Cost Savings Service | `/savings/summaries/{summary_id}` | GET | No |
| 8 | `discover_savings_schema` | Cost Savings Service | `/savings/discovery/schema` | POST | No |
| 9 | `list_invoices` | Billing Service | `/billing/invoices` | GET | No |
| 10 | `get_invoice` | Billing Service | `/billing/invoices/{invoice_id}` | GET | No |
| 11 | `recommend_pricing` | Pricing Service | `/pricing/recommend` | POST | No |
| 12 | `submit_cost_analysis` | Cost Analyzer | `/analyze` | POST | No |
| 13 | `get_cost_analysis_status` | Job State Store + Cost Analyzer | `/status/{scan_id}` (poll) | GET | No |
| 14 | `generate_invoice` | Billing Service | `/billing/invoice/generate` | POST | Yes |

---

## Data Models

### API Key Record (`mcp_api_keys` table)

```
McpApiKey:
    key_id: str                    # UUID, primary key
    key_hash: str                  # SHA-256 hash of the raw key (never store plaintext)
    tier: "operator" | "customer"
    customer_id: str | None        # Required for customer tier
    allowed_tools: list[str]       # Empty = all tools allowed (operator only)
    write_permission: bool         # Enables generate_invoice
    created_at: datetime
    revoked_at: datetime | None
    description: str               # Human-readable label
```

Customer keys reuse existing ScroogeAI platform API keys. The MCP server validates them by checking the `key_hash` against this table. When a customer authenticates via the ScroogeAI platform and receives an API key, that same key can be registered in `mcp_api_keys` with `tier=customer` and the appropriate `customer_id`.

### Scan Job (`mcp_scan_jobs` — Redis hash or in-memory)

```
ScanJob:
    job_id: str                    # MCP-layer job ID (UUID)
    customer_id: str
    upstream_scan_id: str          # Cost Analyzer's scan_id
    status: "pending" | "running" | "completed" | "failed"
    failure_reason: str | None
    report: dict | None            # Cached Cost_Report when completed
    created_at: str                # ISO8601
    updated_at: str                # ISO8601
```

### Tool Permission Grant (embedded in McpApiKey)

Rather than a separate table, tool permissions are stored as a JSON array in `McpApiKey.allowed_tools`. An empty array on an operator key means all tools are permitted. A customer key must have an explicit list.

Example:
```json
{
  "key_id": "key-abc123",
  "tier": "customer",
  "customer_id": "cust-xyz",
  "allowed_tools": [
    "preview_invoice",
    "preview_customer_invoice",
    "get_active_pricing_config",
    "list_pricing_configs",
    "list_invoices",
    "get_invoice"
  ],
  "write_permission": false
}
```

### MCP Error Object

```
McpError:
    code: int          # MCP error code (e.g. -32600 invalid request, -32603 internal)
    message: str       # Human-readable description
    data: dict | None  # Optional upstream detail (status_code, upstream_message)
```

### Audit Log Entry

```
AuditEntry:
    timestamp: str         # ISO8601
    key_id: str
    tier: str
    tool_name: str
    customer_id: str | None
    params_redacted: dict  # Params with secret fields replaced by "***"
    response_status: "ok" | "auth_error" | "upstream_error" | "timeout"
    upstream_status_code: int | None
    duration_ms: int
```

---

## Auth Middleware Design

### Key Validation Flow

```mermaid
flowchart TD
    A[Inbound MCP request] --> B{API key present?}
    B -- No --> E1[Return MCP error: missing credentials]
    B -- Yes --> C[Hash key with SHA-256]
    C --> D[Lookup key_hash in mcp_api_keys]
    D --> E{Found and not revoked?}
    E -- No --> E2[Return MCP error: invalid credentials]
    E -- Yes --> F{Tool in allowed_tools?}
    F -- No --> E3[Return MCP error: not authorized]
    F -- Yes --> G{Write op and write_permission=false?}
    G -- Yes --> E4[Return MCP error: not authorized]
    G -- No --> H{Customer key?}
    H -- Yes --> I[Attach customer_id to context]
    H -- No --> J[Operator context - no tenant restriction]
    I --> K[Emit audit log]
    J --> K
    K --> L[Dispatch to Tool Router]
```

### Tenant Scoping

For customer keys, the tool router injects `customer_id` into every upstream request that accepts it. This prevents a customer key from querying another tenant's data even if the upstream service doesn't enforce it independently.

Tools that accept `customer_id` as a parameter: `ingest_metering_event`, `preview_customer_invoice`, `list_invoices`, `generate_invoice`, `submit_cost_analysis`, `get_cost_analysis_status`.

For `get_cost_analysis_status`, the router checks that the `ScanJob.customer_id` matches the key's `customer_id` before returning results.

---

## Async Job Pattern (Cost Analyzer)

The Cost Analyzer runs scans that take minutes. The MCP server must not block the agent for that duration.

### Submit Flow

```mermaid
sequenceDiagram
    participant Agent
    participant MCP as MCP Server
    participant JS as Job State Store
    participant CA as Cost Analyzer :8006

    Agent->>MCP: tools/call submit_cost_analysis
    MCP->>CA: POST /analyze { repo_url, customer_id, ... }
    CA-->>MCP: { scan_id: "scan-abc", status: "QUEUED" }
    MCP->>JS: store ScanJob { job_id: "job-xyz", upstream_scan_id: "scan-abc", status: "pending" }
    MCP-->>Agent: { job_id: "job-xyz", status: "pending" }
```

The MCP server generates its own `job_id` (UUID) and maps it to the Cost Analyzer's `scan_id`. This decouples the agent-facing API from the upstream implementation.

### Poll Flow

```mermaid
sequenceDiagram
    participant Agent
    participant MCP as MCP Server
    participant JS as Job State Store
    participant CA as Cost Analyzer :8006

    Agent->>MCP: tools/call get_cost_analysis_status { job_id: "job-xyz" }
    MCP->>JS: lookup job_id
    JS-->>MCP: ScanJob { status: "pending", upstream_scan_id: "scan-abc" }
    MCP->>CA: GET /status/scan-abc
    CA-->>MCP: { status: "COMPLETED" }
    MCP->>CA: GET /report/scan-abc
    CA-->>MCP: CostReport { ... }
    MCP->>JS: update ScanJob { status: "completed", report: CostReport }
    MCP-->>Agent: { job_id, status: "completed", report: CostReport }
```

Once a job reaches a terminal state (`completed` or `failed`), the report is cached in the job state store and subsequent polls return immediately without calling the upstream.

---

## Transport Layer Design

### stdio Transport

Activated by `--transport stdio` flag. Used for local agent integration.

- Reads newline-delimited JSON from `stdin`
- Writes newline-delimited JSON to `stdout`
- Logs go to `stderr` only (never stdout)
- No HTTP server is started
- Job state store uses in-process dict (no Redis dependency)

Configuration for Claude Code / Cursor / Kiro `mcp.json`:
```json
{
  "mcpServers": {
    "scrooge": {
      "command": "docker",
      "args": ["run", "--rm", "-i",
               "-e", "MCP_API_KEY=<your-key>",
               "-e", "BILLING_SERVICE_URL=http://host.docker.internal:8002",
               "-e", "PRICING_SERVICE_URL=http://host.docker.internal:8001",
               "-e", "COST_SAVINGS_URL=http://host.docker.internal:8005",
               "-e", "COST_ANALYZER_URL=http://host.docker.internal:8006",
               "scrooge-mcp-server:latest", "--transport", "stdio"]
    }
  }
}
```

### HTTP/SSE Transport

Activated by `--transport http` (default when running as a Docker service).

- FastAPI application on port `8007`
- `POST /mcp` accepts JSON-RPC 2.0 style MCP messages
- `GET /mcp/sse` opens an SSE stream for server-push notifications
- API key passed via `Authorization: Bearer <key>` header
- Job state store uses Redis

---

## Docker Integration

The MCP server is added to `docker-compose.yml` as a new service:

```yaml
  scrooge-mcp-server:
    build:
      context: .
      dockerfile: services/mcp_server/Dockerfile
    image: scrooge-mcp-server:latest
    container_name: scrooge-mcp
    ports:
      - "8007:8007"
    environment:
      - PYTHONPATH=/app
      - MCP_TRANSPORT=http
      - MCP_HTTP_PORT=8007
      - BILLING_SERVICE_URL=http://billing-service:8002
      - PRICING_SERVICE_URL=http://pricing-service:8001
      - COST_SAVINGS_URL=http://cost-savings-backend:8005
      - COST_ANALYZER_URL=http://cost-analyzer-service:8006
      - REDIS_HOST=redis
      - REDIS_PORT=6379
      - MCP_DB_URL=${MCP_DB_URL:-postgresql://user:password@postgres:5432/billing}
      - UPSTREAM_TIMEOUT=10
    depends_on:
      billing-service:
        condition: service_healthy
      pricing-service:
        condition: service_healthy
      cost-savings-backend:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks:
      - scrooge-net
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8007/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 20s
    restart: unless-stopped
```

The `mcp_api_keys` table is created via a migration run at startup (same pattern as billing service migrations).

---

## Error Handling

### MCP Error Codes

| Scenario | MCP Error Code | Message |
|---|---|---|
| Missing API key | -32600 | "Missing credentials" |
| Invalid/revoked API key | -32600 | "Invalid credentials" |
| Tool not authorized | -32600 | "Not authorized" |
| Missing required parameter | -32602 | "Invalid params: {field} is required" |
| Upstream HTTP 4xx | -32602 | "Upstream error: {upstream_message}" |
| Upstream HTTP 5xx | -32603 | "Upstream service error" |
| Upstream timeout | -32603 | "Upstream service timed out" |
| Non-serializable response | -32603 | "Response serialization error" |
| Unknown tool | -32601 | "Method not found" |

### Upstream Error Propagation

When an upstream service returns a non-2xx response, the MCP server:
1. Logs the full upstream response at WARNING level
2. Returns an MCP error with the upstream status code in `data.upstream_status_code`
3. Does NOT expose internal service URLs or stack traces to the agent

### Serialization Safety

Before returning any upstream response, the tool router runs it through a JSON serialization check. Any non-serializable values (e.g., `datetime` objects, `Decimal`) are converted to their string/float equivalents.

---

## Testing Strategy

### Dual Testing Approach

Both unit tests and property-based tests are required. Unit tests cover specific examples and integration points; property tests verify universal correctness across all inputs.

**Property-based testing library**: `hypothesis` (Python). Each property test runs a minimum of 100 iterations.

Each property test is tagged with a comment in the format:
```
# Feature: scrooge-mcp-server, Property N: <property_text>
```

### Unit Tests

- Auth middleware: valid key, revoked key, wrong tier, missing tool permission, write gate
- Tool router: correct upstream URL construction, tenant scoping injection, error mapping
- Job state store: create, update, terminal state caching, customer_id isolation
- Each tool handler: happy path with mocked upstream, upstream 4xx, upstream timeout
- Serialization safety: datetime, Decimal, nested objects

### Property-Based Tests

See Correctness Properties section below. Each property maps to one `@given`-decorated test.

### Integration Tests

- Full stdio transport round-trip with a mock upstream
- HTTP/SSE transport: tool discovery, tool call, SSE stream
- Docker compose smoke test: all 14 tools callable end-to-end

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Tool manifest completeness

*For any* startup configuration, the set of tool names returned by `tools/list` must equal the set of tool names registered in the tool registry — no more, no less.

**Validates: Requirements 1.1, 1.3**

---

### Property 2: Invalid key always rejected

*For any* inbound MCP request carrying an API key that is not present in the key store (or is revoked), the server must return an authentication error and must not forward the request to any upstream service.

**Validates: Requirements 9.1, 9.2**

---

### Property 3: Customer key tenant isolation

*For any* tool invocation using a customer key with `customer_id = C`, the upstream request must contain `customer_id = C` and must never contain a different customer's ID, regardless of what `customer_id` value the agent passes in the tool parameters.

**Validates: Requirements 9.7, 13.6, 14.6**

---

### Property 4: Unauthorized tool call rejected without disclosure

*For any* API key and any tool name not in that key's `allowed_tools`, invoking that tool must return an authorization error, and the error message must not reveal the existence or description of the tool.

**Validates: Requirements 9.5, 9.6**

---

### Property 5: Write gate enforcement

*For any* API key with `write_permission = false`, invoking `generate_invoice` must return an authorization error, regardless of the key's tier or other allowed tools.

**Validates: Requirements 14.5**

---

### Property 6: Preview tools are read-only

*For any* invocation of `preview_invoice` or `preview_customer_invoice` with valid parameters, the upstream Billing Service must receive no POST to `/billing/invoice/generate` — only read endpoints are called.

**Validates: Requirements 2.4, 4.3**

---

### Property 7: Metering event idempotency pass-through

*For any* `ingest_metering_event` call where the `event_id` already exists in the upstream service, the MCP server must return the existing event record and must not create a duplicate — the idempotency guarantee of the upstream is preserved end-to-end.

**Validates: Requirements 3.3**

---

### Property 8: Upstream timeout produces MCP error

*For any* tool invocation where the upstream service does not respond within 10 seconds, the MCP server must return an MCP error with a timeout message and must not block indefinitely.

**Validates: Requirements 10.3**

---

### Property 9: Job submission returns within 2 seconds

*For any* valid `submit_cost_analysis` call, the MCP server must return a `job_id` and `status=pending` within 2 seconds, regardless of how long the upstream scan takes.

**Validates: Requirements 13.2**

---

### Property 10: Job state customer isolation

*For any* `get_cost_analysis_status` call using a customer key with `customer_id = C`, the server must return an error if the requested `job_id` belongs to a different customer, and must never return that job's report.

**Validates: Requirements 13.6**

---

### Property 11: MCP response is always JSON-serializable

*For any* tool invocation that produces a successful upstream response, the MCP result returned to the agent must be fully JSON-serializable (no `datetime`, `Decimal`, or other non-JSON types at the top level or nested).

**Validates: Requirements 11.5**

---

### Property 12: Audit log entry for every request

*For any* inbound MCP tool call (authorized or not), exactly one audit log entry must be emitted containing the key identity, tool name, and response status.

**Validates: Requirements 9.9**
