import uuid
from datetime import datetime, timezone

from ..auth import KeyContext
from ..clients import ClientBundle, UpstreamError
from ..job_store import JobStore, ScanJob


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def handle_submit_cost_analysis(
    params: dict,
    ctx: KeyContext,
    clients: ClientBundle,
    job_store: JobStore,
) -> dict:
    # 1. Determine customer_id
    if ctx.tier == "customer":
        customer_id = ctx.customer_id
    else:
        customer_id = params.get("customer_id")

    # 2. Build upstream body, removing None values
    upstream_body = {
        "customer_id": customer_id,
        "repo_url": params.get("repo_url"),
        "codebase_path": params.get("codebase_path"),
        "scan_options": params.get("scan_options"),
    }
    upstream_body = {k: v for k, v in upstream_body.items() if v is not None}

    # 3. POST to cost analyzer
    response = await clients.cost_analyzer.post("/analyze", body=upstream_body)

    # 4. Generate a new job_id
    job_id = str(uuid.uuid4())

    # 5. Create a ScanJob
    now = _now_iso()
    job = ScanJob(
        job_id=job_id,
        customer_id=customer_id,
        upstream_scan_id=response["scan_id"],
        status="pending",
        failure_reason=None,
        report=None,
        created_at=now,
        updated_at=now,
    )

    # 6. Store the job
    await job_store.create(job)

    # 7. Return job_id and status
    return {"job_id": job_id, "status": "pending"}


async def handle_get_cost_analysis_status(
    params: dict,
    ctx: KeyContext,
    clients: ClientBundle,
    job_store: JobStore,
) -> dict:
    # 1. Look up the job
    job = await job_store.get(params["job_id"])

    # 2. Not found
    if job is None:
        raise UpstreamError(404, f"Job {params['job_id']} not found")

    # 3. Customer isolation check
    if ctx.tier == "customer" and job.customer_id != ctx.customer_id:
        raise UpstreamError(403, "Not authorized")

    # 4. Return cached result for terminal states
    if job.status == "completed":
        return {"job_id": job.job_id, "status": "completed", "report": job.report}
    if job.status == "failed":
        return {"job_id": job.job_id, "status": "failed", "failure_reason": job.failure_reason}

    # 5. Poll upstream for current status
    status_resp = await clients.cost_analyzer.get(f"/status/{job.upstream_scan_id}")

    # 6. Map upstream status to our status
    upstream_status = status_resp.get("status", "")
    if upstream_status in ("COMPLETED", "completed"):
        mapped_status = "completed"
    elif upstream_status in ("FAILED", "failed"):
        mapped_status = "failed"
    else:
        mapped_status = "running"

    # 7. Handle completed
    if mapped_status == "completed":
        report_resp = await clients.cost_analyzer.get(f"/report/{job.upstream_scan_id}")
        await job_store.update(job.job_id, status="completed", report=report_resp)
        return {"job_id": job.job_id, "status": "completed", "report": report_resp}

    # 8. Handle failed
    if mapped_status == "failed":
        failure_reason = status_resp.get("reason", "Unknown error")
        await job_store.update(job.job_id, status="failed", failure_reason=failure_reason)
        return {"job_id": job.job_id, "status": "failed", "failure_reason": failure_reason}

    # 9. Still running
    await job_store.update(job.job_id, status="running")
    return {"job_id": job.job_id, "status": "running"}
