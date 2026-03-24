from ..auth import KeyContext
from ..clients import ClientBundle


async def handle_generate_invoice(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    body = dict(params)
    if ctx.tier == "customer":
        body["customer_id"] = ctx.customer_id
    return await clients.billing.post("/billing/invoice/generate", body=body)
