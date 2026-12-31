"""本地单用户后台任务管理：统一进度、取消、错误与最近任务历史。"""

from __future__ import annotations

import contextvars
import threading
import uuid

from .i18n import t

JOBS: dict[str, dict] = {}
_ORDER: list[str] = []
_CANCEL_EVENTS: dict[str, threading.Event] = {}
_LOCK = threading.RLock()
MAX_JOBS = 80


class ProjectBusyError(RuntimeError):
    def __init__(self, job: dict):
        super().__init__(t("该项目已有任务正在运行"))
        self.job = job


def _prune() -> None:
    while len(_ORDER) > MAX_JOBS:
        old_id = _ORDER[0]
        old = JOBS.get(old_id)
        if old and old.get("status") == "running":
            break
        _ORDER.pop(0)
        JOBS.pop(old_id, None)
        _CANCEL_EVENTS.pop(old_id, None)


def create_job(
    project_id: int | None,
    kind: str,
    title: str,
    *,
    total: int = 0,
    exclusive: bool = True,
    fields: dict | None = None,
) -> dict:
    from . import db

    with _LOCK:
        if exclusive and project_id is not None:
            active = find_active(project_id)
            if active is not None:
                raise ProjectBusyError(active)
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "job_id": job_id,
            "project_id": project_id,
            "kind": kind,
            "title": title,
            "status": "queued",
            "stage": t("准备中"),
            "done": 0,
            "total": int(total or 0),
            "running": True,
            "cancel": False,
            "message": "",
            "error": None,
            "result": None,
            "created_at": db.now(),
            "started_at": None,
            "finished_at": None,
        }
        if fields:
            job.update(fields)
        JOBS[job_id] = job
        _ORDER.append(job_id)
        _CANCEL_EVENTS[job_id] = threading.Event()
        _prune()
        return job


def start_job(
    project_id: int | None,
    kind: str,
    title: str,
    target,
    *,
    total: int = 0,
    exclusive: bool = True,
    fields: dict | None = None,
    args: tuple = (),
    kwargs: dict | None = None,
) -> dict:
    job = create_job(
        project_id,
        kind,
        title,
        total=total,
        exclusive=exclusive,
        fields=fields,
    )
    job_id = job["id"]
    event = _CANCEL_EVENTS[job_id]

    def runner():
        from . import db

        with _LOCK:
            job["status"] = "running"
            job["stage"] = job.get("stage") or t("运行中")
            job["started_at"] = db.now()
        try:
            result = target(job_id, event, job, *args, **(kwargs or {}))
            with _LOCK:
                if event.is_set():
                    job["status"] = "cancelled"
                else:
                    job["status"] = "succeeded"
                job["result"] = result
                if job["status"] == "succeeded":
                    job["stage"] = t("已完成")
        except Exception as exc:
            with _LOCK:
                job["status"] = "failed"
                job["error"] = str(exc)[:2000]
                job["stage"] = t("失败")
        finally:
            with _LOCK:
                job["running"] = False
                job["finished_at"] = db.now()

    # 复制请求线程的 contextvar（含界面语言），否则工作线程里的 t() 只会返回中文
    ctx = contextvars.copy_context()
    threading.Thread(
        target=ctx.run, args=(runner,), daemon=True, name=f"gt-{kind}-{job_id}"
    ).start()
    return job


def get_job(job_id: str) -> dict | None:
    with _LOCK:
        job = JOBS.get(job_id)
        return dict(job) if job else None


def find_active(project_id: int, kind: str | None = None) -> dict | None:
    with _LOCK:
        for job_id in reversed(_ORDER):
            job = JOBS.get(job_id)
            if not job or not job.get("running"):
                continue
            if job.get("project_id") != project_id:
                continue
            if kind and job.get("kind") != kind:
                continue
            return job
    return None


def latest_job(project_id: int, kind: str) -> dict | None:
    with _LOCK:
        for job_id in reversed(_ORDER):
            job = JOBS.get(job_id)
            if job and job.get("project_id") == project_id and job.get("kind") == kind:
                return job
    return None


def list_jobs(project_id: int | None = None, active_only: bool = False) -> list[dict]:
    with _LOCK:
        rows = []
        for job_id in reversed(_ORDER):
            job = JOBS.get(job_id)
            if not job:
                continue
            if project_id is not None and job.get("project_id") != project_id:
                continue
            if active_only and not job.get("running"):
                continue
            rows.append(dict(job))
        return rows


def cancel_job(job_id: str) -> bool:
    with _LOCK:
        job = JOBS.get(job_id)
        if not job or not job.get("running"):
            return False
        job["cancel"] = True
        job["cancel_requested"] = True
        job["stage"] = t("正在取消…")
        event = _CANCEL_EVENTS.get(job_id)
        if event is not None:
            event.set()
        return True


def is_cancelled(job_id: str) -> bool:
    event = _CANCEL_EVENTS.get(job_id)
    return bool(event and event.is_set())


def update_job(job_id: str, **fields) -> None:
    with _LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job.update(fields)
        if fields.get("cancel"):
            event = _CANCEL_EVENTS.get(job_id)
            if event is not None:
                event.set()
