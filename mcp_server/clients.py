import httpx
from dataclasses import dataclass


class UpstreamError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class ServiceClient:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url
        self.timeout = timeout

    async def get(self, path: str, params: dict | None = None) -> dict:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(self.base_url + path, params=params)
                if response.status_code < 200 or response.status_code >= 300:
                    raise UpstreamError(response.status_code, response.text)
                return response.json()
        except httpx.TimeoutException:
            raise UpstreamError(504, "Upstream service timed out")

    async def post(self, path: str, body: dict | None = None) -> dict:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.base_url + path, json=body)
                if response.status_code < 200 or response.status_code >= 300:
                    raise UpstreamError(response.status_code, response.text)
                return response.json()
        except httpx.TimeoutException:
            raise UpstreamError(504, "Upstream service timed out")


class BillingClient(ServiceClient):
    def __init__(self, base_url: str, timeout: float = 10.0):
        super().__init__(base_url, timeout)


class PricingClient(ServiceClient):
    def __init__(self, base_url: str, timeout: float = 10.0):
        super().__init__(base_url, timeout)


class CostSavingsClient(ServiceClient):
    def __init__(self, base_url: str, timeout: float = 10.0):
        super().__init__(base_url, timeout)


class CostAnalyzerClient(ServiceClient):
    def __init__(self, base_url: str, timeout: float = 10.0):
        super().__init__(base_url, timeout)


@dataclass
class ClientBundle:
    billing: BillingClient
    pricing: PricingClient
    cost_savings: CostSavingsClient
    cost_analyzer: CostAnalyzerClient
