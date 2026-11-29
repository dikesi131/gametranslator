"""游戏资源（CG/音频/视频）提取任务：后台线程执行，前端轮询进度。

复用 backend/media 核心库（与 scripts/media_extract.py CLI 同一实现）；
任务模式与批量机翻一致：内存 JOBS 记录 stage/done/total，支持 stop 取消。
"""

import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db
from ..media import ALL_KINDS, extract_media

router = APIRouter(prefix="/api", tags=["media"])

JOBS: dict = {}
JOBS_LOCK = threading.Lock()


class MediaExtractReq(BaseModel):
    kinds: list[str] = list(ALL_KINDS)  # cg / audio / video 子集
    out_dir: str | None = None  # 默认 <游戏目录同级>/media
    audio_format: str = "wav"  # Unity AudioClip：wav=转码 / none=保留原格式
    image_format: str = "png"  # Unity 图片：png/jpg/webp/bmp/tga/none


@router.post("/projects/{pid}/media/extract")
def start_media_extract(pid: int, req: MediaExtractReq):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, "项目不存在")
    kinds = [k for k in ALL_KINDS if k in set(req.kinds)]
    if not kinds:
        raise HTTPException(400, f"非法 kinds: {req.kinds}（可选 {','.join(ALL_KINDS)}）")
    with JOBS_LOCK:
        job = JOBS.get(pid)
        if job and job.get("running"):
            raise HTTPException(409, "该项目已有资源提取任务在运行")

    game_dir = Path(p["game_dir"])
    out_req = (req.out_dir or "").strip()
    out = Path(out_req) if out_req else game_dir.parent / "media"
    job = {
        "project_id": pid,
        "kinds": kinds,
        "out_dir": str(out),
        "stage": "准备中",
        "done": 0,
        "total": 0,
        "running": True,
        "cancel": False,
        "started_at": db.now(),
        "finished_at": None,
        "error": None,
        "report": None,
    }
    with JOBS_LOCK:
        JOBS[pid] = job
    threading.Thread(
        target=_run_job,
        args=(pid, str(game_dir), str(out), kinds, req.audio_format, req.image_format),
        daemon=True,
    ).start()
    return job


@router.get("/projects/{pid}/media/status")
def media_status(pid: int):
    job = JOBS.get(pid)
    return job or {
        "running": False,
        "stage": "",
        "done": 0,
        "total": 0,
        "error": None,
        "report": None,
    }


@router.post("/projects/{pid}/media/stop")
def media_stop(pid: int):
    job = JOBS.get(pid)
    if job and job.get("running"):
        job["cancel"] = True
        return {"ok": True}
    return {"ok": False}


def _run_job(pid, game_dir, out_dir, kinds, audio_format, image_format):
    job = JOBS[pid]

    def progress(stage, done, total):
        job["stage"] = stage
        job["done"] = done
        job["total"] = total

    try:
        job["report"] = extract_media(
            game_dir,
            out_dir,
            kinds,
            options={
                "settings": db.get_settings(),  # AssetStudioMod CLI 路径等
                "audio_format": audio_format,
                "image_format": image_format,
            },
            progress=progress,
            cancel=lambda: bool(job["cancel"]),
        )
    except Exception as exc:
        job["error"] = str(exc)[:1000]
    finally:
        job["running"] = False
        job["finished_at"] = db.now()
