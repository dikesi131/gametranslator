"""游戏资源（CG/音频/视频）提取任务：后台线程执行，前端轮询进度。

复用 backend/media 核心库（与 scripts/media_extract.py CLI 同一实现）；
任务模式与批量机翻一致：内存 JOBS 记录 stage/done/total，支持 stop 取消。
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.i18n import t

from .. import db, jobs
from ..media import ALL_KINDS, extract_media

router = APIRouter(prefix="/api", tags=["media"])


class MediaExtractReq(BaseModel):
    kinds: list[str] = list(ALL_KINDS)  # cg / audio / video 子集
    out_dir: str | None = None  # 默认 <游戏目录同级>/media
    audio_format: str = "wav"  # Unity AudioClip：wav=转码 / none=保留原格式
    image_format: str = "png"  # Unity 图片：png/jpg/webp/bmp/tga/none


@router.post("/projects/{pid}/media/extract")
def start_media_extract(pid: int, req: MediaExtractReq):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, t("项目不存在"))
    kinds = [k for k in ALL_KINDS if k in set(req.kinds)]
    if not kinds:
        raise HTTPException(
            400,
            t(
                "非法 kinds: {kinds}（可选 {ALL_KINDS}）",
                kinds=req.kinds,
                ALL_KINDS=",".join(ALL_KINDS),
            ),
        )
    active = jobs.find_active(pid)
    if active is not None:
        raise HTTPException(
            409, t("该项目已有任务正在运行：{kind}", kind=active.get("title") or active.get("kind"))
        )

    game_dir = Path(p["game_dir"])
    out_req = (req.out_dir or "").strip()
    out = Path(out_req) if out_req else game_dir.parent / "media"
    try:
        job = jobs.start_job(
            pid,
            "media",
            t("资源提取"),
            _run_job,
            fields={
                "kinds": kinds,
                "out_dir": str(out),
                "stage": t("准备中"),
                "done": 0,
                "total": 0,
                "report": None,
            },
            args=(str(game_dir), str(out), kinds, req.audio_format, req.image_format),
        )
    except jobs.ProjectBusyError as exc:
        raise HTTPException(
            409,
            t("该项目已有任务正在运行：{kind}", kind=exc.job.get("title") or exc.job.get("kind")),
        ) from exc
    return job


@router.get("/projects/{pid}/media/status")
def media_status(pid: int):
    job = jobs.latest_job(pid, "media")
    return (
        dict(job)
        if job
        else {
            "running": False,
            "stage": "",
            "done": 0,
            "total": 0,
            "error": None,
            "report": None,
        }
    )


@router.post("/projects/{pid}/media/stop")
def media_stop(pid: int):
    job = jobs.find_active(pid, "media")
    if job and jobs.cancel_job(job["id"]):
        return {"ok": True}
    return {"ok": False}


def _run_job(job_id, event, job, game_dir, out_dir, kinds, audio_format, image_format):
    def progress(stage, done, total):
        job["stage"] = stage
        job["done"] = done
        job["total"] = total

    report = extract_media(
        game_dir,
        out_dir,
        kinds,
        options={
            "settings": db.get_settings(),  # AssetStudioMod CLI 路径等
            "audio_format": audio_format,
            "image_format": image_format,
        },
        progress=progress,
        cancel=lambda: event.is_set() or bool(job.get("cancel")),
    )
    job["report"] = report
    return report
