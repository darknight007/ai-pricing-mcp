from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolDefinition:
    name: str
    description: str
    input_schema: dict
    handler: Any  # async callable, filled in later by router.py
    requires_write: bool = False


TOOL_REGISTRY: dict[str, ToolDefinition] = {
    "preview_invoice": ToolDefinition(
        name="preview_invoice",
        description="Estimate cost for hypothetical usage",
        input_schema={
            "type": "object",
            "properties": {
                "config_id": {"type": "string"},
                "hypothetical_usage": {"type": "object"},
                "period_days": {"type": "integer"},
            },
            "required": ["config_id", "hypothetical_usage"],
        },
        handler=None,
    ),
    "ingest_metering_event": ToolDefinition(
        name="ingest_metering_event",
        description="Submit a usage metering event",
        input_schema={
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "event_type": {"type": "string"},
                "metrics": {"type": "object"},
                "event_id": {"type": "string"},
            },
            "required": ["customer_id", "event_type", "metrics"],
        },
        handler=None,
    ),
    "preview_customer_invoice": ToolDefinition(
        name="preview_customer_invoice",
        description="Preview invoice for a customer",
        input_schema={
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "product_id": {"type": "string"},
                "period_start": {"type": "string"},
                "period_end": {"type": "string"},
            },
            "required": ["customer_id", "product_id", "period_start"],
        },
        handler=None,
    ),
    "get_active_pricing_config": ToolDefinition(
        name="get_active_pricing_config",
        description="Get active pricing config for a product",
        input_schema={
            "type": "object",
            "properties": {
                "product_id": {"type": "string"},
            },
            "required": ["product_id"],
        },
        handler=None,
    ),
    "list_pricing_configs": ToolDefinition(
        name="list_pricing_configs",
        description="List pricing configurations",
        input_schema={
            "type": "object",
            "properties": {
                "product_id": {"type": "string"},
                "status_filter": {"type": "string"},
            },
            "required": [],
        },
        handler=None,
    ),
    "calculate_cost_savings": ToolDefinition(
        name="calculate_cost_savings",
        description="Calculate ROI and cost savings",
        input_schema={
            "type": "object",
            "properties": {
                "feature_name": {"type": "string"},
                "selected_parameters": {"type": "object"},
                "ai_estimated_cost": {"type": "number"},
            },
            "required": ["feature_name", "selected_parameters", "ai_estimated_cost"],
        },
        handler=None,
    ),
    "get_savings_summary": ToolDefinition(
        name="get_savings_summary",
        description="Get a stored savings summary",
        input_schema={
            "type": "object",
            "properties": {
                "summary_id": {"type": "string"},
            },
            "required": ["summary_id"],
        },
        handler=None,
    ),
    "discover_savings_schema": ToolDefinition(
        name="discover_savings_schema",
        description="Discover savings benchmark parameters",
        input_schema={
            "type": "object",
            "properties": {
                "context": {"type": "string"},
                "target_feature_id": {"type": "string"},
            },
            "required": ["context", "target_feature_id"],
        },
        handler=None,
    ),
    "list_invoices": ToolDefinition(
        name="list_invoices",
        description="List invoices",
        input_schema={
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": [],
        },
        handler=None,
    ),
    "get_invoice": ToolDefinition(
        name="get_invoice",
        description="Get a specific invoice",
        input_schema={
            "type": "object",
            "properties": {
                "invoice_id": {"type": "string"},
            },
            "required": ["invoice_id"],
        },
        handler=None,
    ),
    "recommend_pricing": ToolDefinition(
        name="recommend_pricing",
        description="Generate AI pricing recommendation",
        input_schema={
            "type": "object",
            "properties": {
                "costs": {"type": "object"},
                "customer_segment": {
                    "type": "string",
                    "enum": ["smb", "mid_market", "enterprise"],
                },
                "savings": {"type": "object"},
                "value_credits": {"type": "array"},
            },
            "required": ["costs", "customer_segment"],
        },
        handler=None,
    ),
    "submit_cost_analysis": ToolDefinition(
        name="submit_cost_analysis",
        description="Submit async codebase cost analysis",
        input_schema={
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "repo_url": {"type": "string"},
                "codebase_path": {"type": "string"},
                "scan_options": {"type": "object"},
            },
            "required": ["customer_id"],
            "oneOf": [
                {"required": ["repo_url"]},
                {"required": ["codebase_path"]},
            ],
        },
        handler=None,
    ),
    "get_cost_analysis_status": ToolDefinition(
        name="get_cost_analysis_status",
        description="Poll cost analysis job status",
        input_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
            },
            "required": ["job_id"],
        },
        handler=None,
    ),
    "generate_invoice": ToolDefinition(
        name="generate_invoice",
        description="Generate an invoice for a customer",
        input_schema={
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "product_id": {"type": "string"},
                "period_start": {"type": "string"},
                "period_end": {"type": "string"},
            },
            "required": ["customer_id", "product_id", "period_start", "period_end"],
        },
        handler=None,
        requires_write=True,
    ),
}


def get_tool_manifest() -> list[dict]:
    """Return the MCP tool manifest list for tools/list responses."""
    return [
        {
            "name": td.name,
            "description": td.description,
            "inputSchema": td.input_schema,
        }
        for td in TOOL_REGISTRY.values()
    ]


def register_handlers() -> None:
    """Wire handler functions into the tool registry. Call once at startup."""
    from .handlers.pricing import (
        handle_preview_invoice,
        handle_get_active_pricing_config,
        handle_list_pricing_configs,
        handle_recommend_pricing,
    )
    from .handlers.billing import (
        handle_ingest_metering_event,
        handle_preview_customer_invoice,
        handle_list_invoices,
        handle_get_invoice,
    )
    from .handlers.savings import (
        handle_calculate_cost_savings,
        handle_get_savings_summary,
        handle_discover_savings_schema,
    )
    from .handlers.invoice_write import handle_generate_invoice
    from .handlers.cost_analyzer import (
        handle_submit_cost_analysis,
        handle_get_cost_analysis_status,
    )

    TOOL_REGISTRY["preview_invoice"].handler = handle_preview_invoice
    TOOL_REGISTRY["ingest_metering_event"].handler = handle_ingest_metering_event
    TOOL_REGISTRY["preview_customer_invoice"].handler = handle_preview_customer_invoice
    TOOL_REGISTRY["get_active_pricing_config"].handler = handle_get_active_pricing_config
    TOOL_REGISTRY["list_pricing_configs"].handler = handle_list_pricing_configs
    TOOL_REGISTRY["calculate_cost_savings"].handler = handle_calculate_cost_savings
    TOOL_REGISTRY["get_savings_summary"].handler = handle_get_savings_summary
    TOOL_REGISTRY["discover_savings_schema"].handler = handle_discover_savings_schema
    TOOL_REGISTRY["list_invoices"].handler = handle_list_invoices
    TOOL_REGISTRY["get_invoice"].handler = handle_get_invoice
    TOOL_REGISTRY["recommend_pricing"].handler = handle_recommend_pricing
    TOOL_REGISTRY["submit_cost_analysis"].handler = handle_submit_cost_analysis
    TOOL_REGISTRY["get_cost_analysis_status"].handler = handle_get_cost_analysis_status
    TOOL_REGISTRY["generate_invoice"].handler = handle_generate_invoice
