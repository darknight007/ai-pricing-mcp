# Requirements Document

## Introduction

The ScroogeAI MCP Server exposes ScroogeAI's pricing and billing capabilities as MCP (Model Context Protocol) tools, enabling any MCP-compatible AI agent (Claude Code, Cursor, Kiro, custom agents) to programmatically discover and invoke cost estimation, billing preview, usage analysis, discount application, and cost savings recommendations. This creates an agent-to-agent interoperability layer on top of the existing ScroogeAI microservices stack.

## Glossary

- **MCP_Server**: The new Model Context Protocol server that wraps ScroogeAI services and exposes them as MCP tools.
- **MCP_Tool**: A named, schema-described callable function exposed via the MCP protocol that agent consumers can discover and invoke.
- **Agent_Consumer**: Any MCP-compatible AI agent (e.g., Claude Code, Cursor, Kiro) that connects to the MCP_Server to use ScroogeAI capabilities.
- **Billing_Service**: The existing ScroogeAI microservice at port 8002 responsible for invoicing, metering, and payment.
- **Pricing_Service**: The existing ScroogeAI microservice at port 8001 responsible for pricing recommendations, configurations, and invoice previews.
- **Cost_Savings_Service**: The existing ScroogeAI microservice at port 8005 responsible for ROI calculation and value driver discovery.
- **Cost_Analyzer**: The existing ScroogeAI agentic service that scans codebases to discover cost drivers.
- **Rating_Engine**: The existing pricing agent component that rates metering events against pricing configurations.
- **API_Key**: A secret token issued to an Agent_Consumer to authenticate requests to the MCP_Server.
- **Customer_ID**: A tenant identifier used to scope billing and metering data within ScroogeAI.
- **Pricing_Config**: A versioned pricing configuration object containing components (BASE_FEE, USAGE, OUTCOME, SEAT, etc.).
- **Metering_Event**: A usage event record with a type, metrics, and customer attribution.
- **Preview_Response**: A read-only simulated invoice result with line items and subtotal.
- **Cost_Report**: The output of the Cost_Analyzer containing categorized cost drivers and monthly estimates.
- **Scan_Job**: An async Cost_Analyzer task identified by a `job_id`, with a lifecycle of `pending → running → completed | failed`.
- **Operator_Key**: An API_Key with cross-tenant access, issued to ScroogeAI's own internal agents.
- **Customer_Key**: An API_Key scoped to a single Customer_ID, reusable from the existing ScroogeAI platform (no separate issuance required).

---

## Requirements

### Requirement 1: MCP Tool Discovery

**User Story:** As an Agent_Consumer, I want to discover all available ScroogeAI tools via the MCP protocol, so that I can understand what pricing and billing capabilities are available without reading documentation.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a tool manifest listing all available MCP_Tools with their names, descriptions, and input schemas in compliance with the MCP specification.
2. WHEN an Agent_Consumer sends an MCP `tools/list` request, THE MCP_Server SHALL respond with the complete list of registered MCP_Tools within 500ms.
3. THE MCP_Server SHALL include a JSON Schema for each MCP_Tool's input parameters so that Agent_Consumers can validate requests before sending them.

---

### Requirement 2: Cost Estimation Tool

**User Story:** As an Agent_Consumer, I want to estimate the cost of a hypothetical usage scenario against a pricing configuration, so that I can inform users of expected charges before they commit.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `preview_invoice` MCP_Tool that accepts a `config_id`, a `hypothetical_usage` map of dimension-to-quantity, and an optional `period_days` parameter.
2. WHEN the `preview_invoice` tool is invoked with a valid `config_id` and `hypothetical_usage`, THE MCP_Server SHALL return a Preview_Response containing line items, subtotal, currency, and a disclaimer note.
3. WHEN the `preview_invoice` tool is invoked with an invalid or non-existent `config_id`, THE MCP_Server SHALL return a structured error response with a descriptive message.
4. THE `preview_invoice` tool SHALL be read-only and SHALL NOT persist any data or trigger any billing actions.
5. WHEN `period_days` is omitted, THE MCP_Server SHALL default to 30 days for the preview calculation.

---

### Requirement 3: Usage Metering Tool

**User Story:** As an Agent_Consumer, I want to submit usage metering events on behalf of a customer, so that the agent's work is tracked and can be billed accurately.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose an `ingest_metering_event` MCP_Tool that accepts a `customer_id`, `event_type`, `metrics` map, and an optional `event_id`.
2. WHEN the `ingest_metering_event` tool is invoked with valid parameters, THE MCP_Server SHALL forward the event to the Billing_Service and return a confirmation with the assigned `event_id` and ingestion timestamp.
3. IF the `event_id` provided already exists, THEN THE MCP_Server SHALL return the existing event record without creating a duplicate (idempotent behavior).
4. WHEN the `ingest_metering_event` tool is invoked with a missing required field, THE MCP_Server SHALL return a structured validation error before forwarding to the Billing_Service.

---

### Requirement 4: Billing Preview Tool

**User Story:** As an Agent_Consumer, I want to preview what an invoice would look like for a customer over a given period, so that I can surface billing transparency to end users.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `preview_customer_invoice` MCP_Tool that accepts a `customer_id`, `product_id`, `period_start`, and optional `period_end`.
2. WHEN the `preview_customer_invoice` tool is invoked with valid parameters, THE MCP_Server SHALL call the Billing_Service preview endpoint and return the resulting Invoice object.
3. THE `preview_customer_invoice` tool SHALL be read-only and SHALL NOT generate or persist an actual invoice.
4. WHEN `period_end` is omitted, THE MCP_Server SHALL default to the current UTC timestamp.

---

### Requirement 5: Pricing Configuration Retrieval Tool

**User Story:** As an Agent_Consumer, I want to retrieve active pricing configurations for a product, so that I can understand the current pricing structure when advising users.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `get_active_pricing_config` MCP_Tool that accepts a `product_id`.
2. WHEN the `get_active_pricing_config` tool is invoked with a valid `product_id`, THE MCP_Server SHALL return the active Pricing_Config including all components, tiers, and metadata.
3. WHEN no active Pricing_Config exists for the given `product_id`, THE MCP_Server SHALL return a structured error response indicating no active configuration was found.
4. THE MCP_Server SHALL expose a `list_pricing_configs` MCP_Tool that accepts optional `product_id` and `status_filter` parameters and returns a list of matching Pricing_Config summaries.

---

### Requirement 6: Cost Savings Analysis Tool

**User Story:** As an Agent_Consumer, I want to calculate the ROI and cost savings for a given AI feature, so that I can help users justify the cost of using AI agents.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `calculate_cost_savings` MCP_Tool that accepts a `feature_name`, `selected_parameters` map, and `ai_estimated_cost`.
2. WHEN the `calculate_cost_savings` tool is invoked with valid parameters, THE MCP_Server SHALL call the Cost_Savings_Service and return a savings result including estimated savings, ROI percentage, and payback period.
3. THE MCP_Server SHALL expose a `get_savings_summary` MCP_Tool that accepts a `summary_id` and returns the stored SavingsSummary.
4. WHEN the `calculate_cost_savings` tool is invoked with a `feature_name` that has no benchmark data, THE MCP_Server SHALL return a structured error with a suggestion to use the `discover_savings_schema` tool first.

---

### Requirement 7: Savings Schema Discovery Tool

**User Story:** As an Agent_Consumer, I want to discover the relevant human benchmark parameters for a specific AI feature, so that I can prompt users for the right inputs before calculating ROI.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `discover_savings_schema` MCP_Tool that accepts a `context` string and a `target_feature_id`.
2. WHEN the `discover_savings_schema` tool is invoked with valid parameters, THE MCP_Server SHALL return a FeatureConfigSchema containing suggested human roles, time benchmarks, and hourly rates.
3. WHEN the `discover_savings_schema` tool is invoked with an empty `context`, THE MCP_Server SHALL return a validation error before calling the Cost_Savings_Service.

---

### Requirement 8: Invoice Retrieval Tools

**User Story:** As an Agent_Consumer, I want to retrieve existing invoices for a customer, so that I can answer billing questions without requiring the user to open the billing dashboard.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `list_invoices` MCP_Tool that accepts an optional `customer_id` and `limit` parameter and returns a list of invoice summaries.
2. THE MCP_Server SHALL expose a `get_invoice` MCP_Tool that accepts an `invoice_id` and returns the full Invoice object with all line items.
3. WHEN the `get_invoice` tool is invoked with a non-existent `invoice_id`, THE MCP_Server SHALL return a structured error response.

---

### Requirement 9: Authentication and Authorization

**User Story:** As a ScroogeAI operator, I want all MCP_Tool invocations to be authenticated and authorized, so that only permitted Agent_Consumers can access billing and pricing data.

#### Acceptance Criteria

1. THE MCP_Server SHALL require an API_Key on every inbound MCP connection or request.
2. WHEN a request is received without a valid API_Key, THE MCP_Server SHALL reject the request with an authentication error and SHALL NOT forward the request to any downstream service.
3. THE MCP_Server SHALL support two API_Key tiers: Operator_Keys with cross-tenant access for ScroogeAI's internal agents, and Customer_Keys scoped to a single Customer_ID for customer-facing agents.
4. THE MCP_Server SHALL accept existing ScroogeAI platform API keys as valid Customer_Keys, so that customers can authenticate MCP calls using the same keys they already use for the ScroogeAI platform without requiring separate key issuance.
5. THE MCP_Server SHALL associate each API_Key with a set of permitted MCP_Tools, so that an Agent_Consumer can only invoke tools it is authorized to use.
6. WHEN an Agent_Consumer invokes a tool it is not authorized for, THE MCP_Server SHALL return an authorization error without revealing the existence of other tools.
7. WHILE a Customer_Key is in use, THE MCP_Server SHALL restrict all data access to the Customer_ID associated with that key and SHALL NOT permit cross-tenant data access.
8. WHILE an Operator_Key is in use, THE MCP_Server SHALL permit cross-tenant data access for the tools granted to that key.
9. THE MCP_Server SHALL log every tool invocation with the API_Key identity, key tier, tool name, parameters (with secrets redacted), and response status for audit purposes.

---

### Requirement 10: Service Routing and Resilience

**User Story:** As a ScroogeAI operator, I want the MCP_Server to reliably route tool calls to the correct backend services, so that agent consumers get consistent responses even when individual services are temporarily unavailable.

#### Acceptance Criteria

1. THE MCP_Server SHALL route each MCP_Tool invocation to the appropriate upstream ScroogeAI service (Billing_Service, Pricing_Service, or Cost_Savings_Service) based on a static tool-to-service routing table.
2. WHEN an upstream service returns an HTTP error, THE MCP_Server SHALL return a structured MCP error response containing the upstream status code and a human-readable message.
3. WHEN an upstream service does not respond within 10 seconds, THE MCP_Server SHALL return a timeout error to the Agent_Consumer.
4. THE MCP_Server SHALL be deployable as a Docker container alongside the existing ScroogeAI platform services using the existing `docker-compose.yml` orchestration.

---

### Requirement 11: MCP Protocol Compliance

**User Story:** As an Agent_Consumer developer, I want the MCP_Server to fully comply with the MCP specification, so that standard MCP client libraries work without custom integration code.

#### Acceptance Criteria

1. THE MCP_Server SHALL implement the MCP `initialize`, `tools/list`, and `tools/call` message types as defined in the MCP specification.
2. THE MCP_Server SHALL support the stdio transport for local agent integration (e.g., Claude Code, Cursor, Kiro running locally).
3. WHERE HTTP/SSE transport is configured, THE MCP_Server SHALL also support HTTP with Server-Sent Events transport for remote agent integration.
4. THE MCP_Server SHALL return MCP-compliant error objects with `code` and `message` fields for all error conditions.
5. WHEN a tool call results in a non-JSON-serializable value from an upstream service, THE MCP_Server SHALL serialize the response to a JSON-compatible format before returning it to the Agent_Consumer.

---

### Requirement 12: Pricing Recommendation Tool

**User Story:** As an Agent_Consumer, I want to generate AI-powered pricing recommendations for a product, so that I can help ScroogeAI customers set optimal pricing strategies.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `recommend_pricing` MCP_Tool that accepts a `costs` object, optional `savings` summary, optional `value_credits` list, and a `customer_segment` (smb, mid_market, or enterprise).
2. WHEN the `recommend_pricing` tool is invoked with valid parameters, THE MCP_Server SHALL call the Pricing_Service and return a PricingRecommendation containing the generated Pricing_Config and reasoning.
3. WHEN `customer_segment` is not one of the allowed values, THE MCP_Server SHALL return a validation error before calling the Pricing_Service.

---

### Requirement 13: Cost Analyzer Async Scan Tool

**User Story:** As an Agent_Consumer, I want to submit a codebase scan to the Cost_Analyzer and poll for its result, so that I can discover cost drivers in a customer's codebase without blocking the agent on a long-running operation.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `submit_cost_analysis` MCP_Tool that accepts a `customer_id`, a `repo_url` or `codebase_path`, and optional `scan_options`, and returns a `job_id` and initial `status` of `pending`.
2. WHEN the `submit_cost_analysis` tool is invoked with valid parameters, THE MCP_Server SHALL submit the scan job to the Cost_Analyzer and return the `job_id` within 2 seconds without waiting for the scan to complete.
3. THE MCP_Server SHALL expose a `get_cost_analysis_status` MCP_Tool that accepts a `job_id` and returns the current Scan_Job status (`pending`, `running`, `completed`, or `failed`) and, when status is `completed`, the full Cost_Report.
4. WHEN the `get_cost_analysis_status` tool is invoked with a `job_id` whose status is `failed`, THE MCP_Server SHALL return the failure reason alongside the `failed` status.
5. WHEN the `get_cost_analysis_status` tool is invoked with a non-existent `job_id`, THE MCP_Server SHALL return a structured error response.
6. IF a Customer_Key is used to invoke `get_cost_analysis_status`, THEN THE MCP_Server SHALL only return results for Scan_Jobs belonging to the key's associated Customer_ID.
7. THE MCP_Server SHALL route Cost_Analyzer tool calls to the Cost_Analyzer service and SHALL apply the same 10-second upstream timeout defined in Requirement 10 to the job submission step only; polling calls SHALL return immediately from job state storage.

---

### Requirement 14: Invoice Generation Tool

**User Story:** As an Agent_Consumer, I want to trigger invoice generation for a customer, so that agents can automate end-of-period billing without requiring a human to initiate it through the dashboard.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose a `generate_invoice` MCP_Tool that accepts a `customer_id`, `product_id`, `period_start`, and `period_end`, and returns the generated Invoice object including its `invoice_id`, line items, total, and status.
2. WHEN the `generate_invoice` tool is invoked with valid parameters, THE MCP_Server SHALL call the Billing_Service invoice generation endpoint and return the resulting Invoice object.
3. IF an invoice already exists for the given `customer_id`, `product_id`, and period, THEN THE MCP_Server SHALL return the existing Invoice without creating a duplicate (idempotent behavior).
4. WHEN the `generate_invoice` tool is invoked with a missing required field, THE MCP_Server SHALL return a structured validation error before forwarding to the Billing_Service.
5. THE MCP_Server SHALL restrict the `generate_invoice` tool to API_Keys that have been explicitly granted write permissions, and SHALL return an authorization error for keys without this grant.
6. WHEN a Customer_Key invokes `generate_invoice`, THE MCP_Server SHALL only permit invoice generation for the Customer_ID associated with that key.
