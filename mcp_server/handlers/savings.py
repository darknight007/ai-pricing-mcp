from ..auth import KeyContext
from ..clients import ClientBundle


async def handle_calculate_cost_savings(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.cost_savings.post("/savings/calculate_interactive", body=params)


async def handle_get_savings_summary(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.cost_savings.get(f"/savings/summaries/{params['summary_id']}")


async def handle_discover_savings_schema(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    if params.get("context", "").strip() == "":
        raise ValueError("context must not be empty")
    return await clients.cost_savings.post("/savings/discovery/schema", body=params)
