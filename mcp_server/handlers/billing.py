from ..auth import KeyContext
from ..clients import ClientBundle


async def handle_ingest_metering_event(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    body = dict(params)
    if ctx.tier == "customer":
        body["customer_id"] = ctx.customer_id
    return await clients.billing.post("/meter/events", body=body)


async def handle_preview_customer_invoice(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    body = dict(params)
    if ctx.tier == "customer":
        body["customer_id"] = ctx.customer_id
    return await clients.billing.post("/billing/invoices/preview", body=body)


async def handle_list_invoices(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    qp = dict(params)
    if ctx.tier == "customer":
        qp["customer_id"] = ctx.customer_id
    return await clients.billing.get("/billing/invoices", params=qp)


async def handle_get_invoice(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.billing.get(f"/billing/invoices/{params['invoice_id']}")
