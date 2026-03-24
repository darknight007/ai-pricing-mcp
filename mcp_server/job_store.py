import uuid
import json
import dataclasses
from datetime import datetime, timezone
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

import redis.asyncio as aioredis


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ScanJob:
    job_id: str
    customer_id: str
    upstream_scan_id: str
    status: str  # "pending" | "running" | "completed" | "failed"
    failure_reason: Optional[str]
    report: Optional[dict]
    created_at: str  # ISO8601
    updated_at: str  # ISO8601


class JobStore(ABC):
    @abstractmethod
    async def create(self, job: ScanJob) -> None:
        ...

    @abstractmethod
    async def get(self, job_id: str) -> Optional[ScanJob]:
        ...

    @abstractmethod
    async def update(self, job_id: str, **kwargs) -> None:
        ...


class InMemoryJobStore(JobStore):
    def __init__(self) -> None:
        self._store: dict[str, ScanJob] = {}

    async def create(self, job: ScanJob) -> None:
        self._store[job.job_id] = job

    async def get(self, job_id: str) -> Optional[ScanJob]:
        return self._store.get(job_id)

    async def update(self, job_id: str, **kwargs) -> None:
        job = self._store.get(job_id)
        if job is None:
            return
        kwargs["updated_at"] = _now_iso()
        self._store[job_id] = dataclasses.replace(job, **kwargs)


class RedisJobStore(JobStore):
    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._client: Optional[aioredis.Redis] = None

    def _get_client(self) -> aioredis.Redis:
        if self._client is None:
            self._client = aioredis.from_url(self._redis_url)
        return self._client

    def _key(self, job_id: str) -> str:
        return f"mcp:job:{job_id}"

    def _serialize(self, job: ScanJob) -> dict:
        d = dataclasses.asdict(job)
        d["report"] = json.dumps(d["report"]) if d["report"] is not None else ""
        d["failure_reason"] = d["failure_reason"] or ""
        return {k: str(v) for k, v in d.items()}

    def _deserialize(self, data: dict) -> ScanJob:
        report_raw = data.get("report", "")
        report = json.loads(report_raw) if report_raw else None
        failure_reason = data.get("failure_reason") or None
        return ScanJob(
            job_id=data["job_id"],
            customer_id=data["customer_id"],
            upstream_scan_id=data["upstream_scan_id"],
            status=data["status"],
            failure_reason=failure_reason,
            report=report,
            created_at=data["created_at"],
            updated_at=data["updated_at"],
        )

    async def create(self, job: ScanJob) -> None:
        client = self._get_client()
        await client.hset(self._key(job.job_id), mapping=self._serialize(job))

    async def get(self, job_id: str) -> Optional[ScanJob]:
        client = self._get_client()
        data = await client.hgetall(self._key(job_id))
        if not data:
            return None
        # redis.asyncio returns bytes keys/values
        decoded = {k.decode() if isinstance(k, bytes) else k: v.decode() if isinstance(v, bytes) else v
                   for k, v in data.items()}
        return self._deserialize(decoded)

    async def update(self, job_id: str, **kwargs) -> None:
        client = self._get_client()
        kwargs["updated_at"] = _now_iso()
        if "report" in kwargs:
            kwargs["report"] = json.dumps(kwargs["report"]) if kwargs["report"] is not None else ""
        if "failure_reason" in kwargs:
            kwargs["failure_reason"] = kwargs["failure_reason"] or ""
        await client.hset(self._key(job_id), mapping={k: str(v) for k, v in kwargs.items()})


def get_job_store(redis_url: Optional[str]) -> JobStore:
    if redis_url is not None:
        return RedisJobStore(redis_url)
    return InMemoryJobStore()
