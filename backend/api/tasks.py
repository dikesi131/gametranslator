"""统一后台任务查询与取消 API。"""

from fastapi import APIRouter, HTTPException

from backend.i18n import t

from .. import jobs

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("")
def list_tasks(project_id: int | None = None, active: bool = False):
    return {"jobs": jobs.list_jobs(project_id=project_id, active_only=active)}


@router.get("/{job_id}")
def get_task(job_id: str):
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(404, t("任务不存在"))
    return job


@router.post("/{job_id}/cancel")
def cancel_task(job_id: str):
    if not jobs.get_job(job_id):
        raise HTTPException(404, t("任务不存在"))
    return {"ok": jobs.cancel_job(job_id)}
