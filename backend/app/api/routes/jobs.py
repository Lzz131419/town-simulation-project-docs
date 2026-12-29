"""A user may only read their own asynchronous jobs."""
from fastapi import APIRouter, Depends, HTTPException

from ...infra import delivery
from ...infra.models import User
from ...infra.security import current_user

router = APIRouter(tags=["jobs"])


@router.get("/api/jobs/{job_id}")
def status(job_id: int, user: User = Depends(current_user)) -> dict:
    row = delivery.job(job_id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "未找到任务")
    return {"id": row.id, "kind": row.kind, "status": row.status, "duplicates": row.duplicates,
            "result": row.result if row.status == "done" else None, "error": row.error,
            "attempts": row.attempts}
