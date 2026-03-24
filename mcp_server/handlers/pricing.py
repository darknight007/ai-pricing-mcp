from ..auth import KeyContext
from ..clients import ClientBundle


async def handle_preview_invoice(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.pricing.post("/pricing/preview", body=params)


async def handle_get_active_pricing_config(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.pricing.get(f"/pricing/configs/{params['product_id']}/active")


async def handle_list_pricing_configs(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.pricing.get(
        "/pricing/configs",
        params={k: v for k, v in params.items() if v is not None},
    )


async def handle_recommend_pricing(params: dict, ctx: KeyContext, clients: ClientBundle) -> dict:
    return await clients.pricing.post("/pricing/recommend", body=params)
