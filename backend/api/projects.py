"""项目管理：创建（自动识别引擎）、提取入库、回填、导出。"""

import csv
import io
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from backend.i18n import t

from .. import db, engines, inject_ops, jobs
from ..engines.rpgmaker import hendrix

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str = ""
    game_dir: str


class InjectReq(BaseModel):
    mode: str = "patch"  # patch=改动文件写到 out_dir；game=直接覆盖游戏目录
    out_dir: str | None = None
    options: dict | None = None  # 引擎特定选项（如 Unity: formats/font_ttf/font_names/lang）
    preview_id: str | None = None  # 复用预览沙箱，避免二次生成
    background: bool = False  # true 时返回后台任务


class RollbackReq(BaseModel):
    force: bool = False


def _stats(pid):
    return db.query_one(
        """
        SELECT COUNT(*) AS total,
               COALESCE(SUM(translation != ''), 0) AS translated,
               COALESCE(SUM(status='mt'), 0)       AS mt,
               COALESCE(SUM(status='done'), 0)     AS done,
               COALESCE(SUM(status='reviewed'), 0) AS reviewed,
               COALESCE(SUM(LENGTH(source)), 0)    AS src_chars,
               COALESCE(SUM(CASE WHEN translation != '' THEN LENGTH(source) ELSE 0 END), 0) AS done_chars
        FROM entries WHERE project_id=?""",
        (pid,),
    )


def _project_dict(pid):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, t("项目不存在"))
    p["meta"] = json.loads(p.get("meta") or "{}")
    p["stats"] = _stats(pid)
    return p


@router.get("")
def list_projects():
    rows = db.query("SELECT * FROM projects ORDER BY id DESC")
    for r in rows:
        r["meta"] = json.loads(r.get("meta") or "{}")
        r["stats"] = _stats(r["id"])
    return rows


@router.post("")
def create_project(req: ProjectCreate):
    game_dir = Path(req.game_dir.strip().strip('"'))
    if not game_dir.is_dir():
        raise HTTPException(400, t("目录不存在: {game_dir}", game_dir=game_dir))
    eid, _ = engines.detect_engine(game_dir)
    if eid is None:
        raise HTTPException(
            400,
            t(
                "无法识别引擎：目前支持 RPG Maker MV/MZ（data/System.json 或 www/data/System.json）、Pixel Game Maker MV（Resources/data/project.json）、Unity（UnityPlayer.dll + *_Data）、TyranoScript（*_tyrano_data.sav / tyrano/ + data/scenario / app.asar 内 tyrano 树）与 Godot（未加密 .pck，含 Tyrano .ks / JSON）"
            ),
        )
    name = req.name.strip() or game_dir.name
    db.execute(
        "INSERT INTO projects(name,game_dir,engine,meta,created_at,updated_at) VALUES(?,?,?,?,?,?)",
        (name, str(game_dir), eid, "{}", db.now(), db.now()),
    )
    pid = db.query_one("SELECT last_insert_rowid() AS id")["id"]
    return _project_dict(pid)


@router.get("/{pid}")
def get_project(pid: int):
    return _project_dict(pid)


@router.delete("/{pid}")
def delete_project(pid: int):
    inject_ops.cleanup_project(pid)
    db.execute("DELETE FROM projects WHERE id=?", (pid,))
    return {"ok": True}


def _extract_sync(pid: int) -> dict:
    p = _project_dict(pid)
    adapter = engines.get_adapter(p["engine"])
    try:
        entries, meta = adapter.extract(p["game_dir"], options={"settings": db.get_settings()})
    except Exception as exc:
        raise HTTPException(400, t("提取失败: {exc}", exc=exc)) from exc
    before = db.query_one("SELECT COUNT(*) AS c FROM entries WHERE project_id=?", (pid,))["c"]
    ts = db.now()
    db.executemany(
        """INSERT INTO entries(project_id,kind,file,json_path,context,source,status,updated_at)
           VALUES(?,?,?,?,?,?,'new',?)
           ON CONFLICT(project_id,file,json_path,kind) DO UPDATE SET
             source=excluded.source, context=excluded.context, updated_at=excluded.updated_at""",
        [
            (
                pid,
                e["kind"],
                e["file"],
                e["json_path"],
                json.dumps(e["context"], ensure_ascii=False),
                e["source"],
                ts,
            )
            for e in entries
        ],
    )
    db.execute(
        "UPDATE projects SET meta=?, updated_at=? WHERE id=?",
        (json.dumps(meta, ensure_ascii=False), ts, pid),
    )
    after = db.query_one("SELECT COUNT(*) AS c FROM entries WHERE project_id=?", (pid,))["c"]
    new = after - before
    return {
        "extracted": len(entries),
        "new": new,
        "updated_existing": len(entries) - new,
        "meta": meta,
        "stats": _stats(pid),
    }


@router.post("/{pid}/extract")
def extract(pid: int):
    return _extract_sync(pid)


def _run_extract_job(job_id, event, job, pid):
    result = _extract_sync(pid)
    job["done"] = int(result.get("extracted") or 0)
    job["total"] = job["done"]
    job["stage"] = t("已完成")
    return result


@router.post("/{pid}/extract/start")
def extract_start(pid: int):
    _project_dict(pid)
    active = jobs.find_active(pid)
    if active is not None:
        raise HTTPException(
            409, t("该项目已有任务正在运行：{kind}", kind=active.get("title") or active.get("kind"))
        )
    try:
        return jobs.start_job(
            pid,
            "extract",
            t("提取文本"),
            _run_extract_job,
            args=(pid,),
            fields={"extracted": 0},
        )
    except jobs.ProjectBusyError as exc:
        raise HTTPException(
            409,
            t("该项目已有任务正在运行：{kind}", kind=exc.job.get("title") or exc.job.get("kind")),
        ) from exc


@router.get("/{pid}/overview")
def project_overview(pid: int):
    project = _project_dict(pid)
    stats = project.get("stats") or {}
    cfg = db.get_settings()
    from . import bootstrap, qa

    try:
        qa_summary = qa.summary_counts(pid)
    except Exception:
        qa_summary = {"total": 0, "by_severity": {}, "by_category": {}, "untranslated": 0}
    ops = inject_ops.list_operations(pid, limit=1)
    latest_op = ops[0] if ops else None
    active = jobs.find_active(pid)
    by_status = stats.get("by_status") or {}
    llm_configured = bool(cfg.get("llm_base_url") and cfg.get("llm_model"))
    from ..translate.free_web import fallback_enabled, provider_names

    fallback_ready = bool(fallback_enabled(cfg) and provider_names(cfg.get("fallback_providers")))
    translate_ready = llm_configured or fallback_ready
    tools = bootstrap.detect_tools(cfg)
    if not stats.get("total"):
        next_action = {
            "kind": "extract",
            "label": t("提取文本"),
            "reason": t("项目中还没有文本条目"),
        }
    elif not translate_ready:
        next_action = {
            "kind": "configure_llm",
            "label": t("配置翻译模型"),
            "reason": t("尚未配置 LLM Base URL/模型，且免费接口降级未开启"),
        }
    elif stats.get("translated", 0) < stats.get("total", 0):
        pending = stats.get("total", 0) - stats.get("translated", 0)
        next_action = {
            "kind": "translate",
            "label": t("翻译未翻译条目"),
            "reason": t("还有 {pending} 条未翻译", pending=pending),
        }
    elif by_status.get("mt", 0):
        next_action = {
            "kind": "review",
            "label": t("校对机翻条目"),
            "reason": t("有 {mt} 条机翻待校对", mt=by_status.get("mt", 0)),
        }
    elif qa_summary.get("total", 0) or qa_summary.get("untranslated", 0):
        next_action = {
            "kind": "qa",
            "label": t("处理质量问题"),
            "reason": t(
                "QA 发现 {total} 个问题 / {untranslated} 条未翻译",
                total=qa_summary.get("total", 0),
                untranslated=qa_summary.get("untranslated", 0),
            ),
        }
    else:
        next_action = {
            "kind": "inject",
            "label": t("预览并回填"),
            "reason": t("翻译与校对已完成"),
        }
    return {
        "project": project,
        "stats": stats,
        "qa_summary": qa_summary,
        "latest_inject": latest_op,
        "active_job": active,
        "llm_configured": llm_configured,
        "fallback_ready": fallback_ready,
        "translate_ready": translate_ready,
        "external_tools": tools,
        "next_action": next_action,
    }


@router.post("/{pid}/extract/stop")
def extract_stop(pid: int):
    active = jobs.find_active(pid, "extract")
    if active and jobs.cancel_job(active["id"]):
        return {"ok": True}
    return {"ok": False}


def _run_inject_preview_job(job_id, event, job, pid, req):
    if event.is_set():
        return None
    job["stage"] = t("生成沙箱 / 分析文件")
    return inject_ops.preview_inject(pid, mode=req.mode, out_dir=req.out_dir, options=req.options)


def _run_inject_job(job_id, event, job, pid, req):
    if event.is_set():
        return None
    job["stage"] = t("备份 / 写入 / 验证")
    return inject_ops.execute_inject(
        pid,
        mode=req.mode,
        out_dir=req.out_dir,
        options=req.options,
        preview_id=req.preview_id,
    )


@router.post("/{pid}/inject/preview")
def inject_preview(pid: int, req: InjectReq):
    _project_dict(pid)
    if req.background:
        try:
            return jobs.start_job(
                pid,
                "inject_preview",
                t("回填预览"),
                _run_inject_preview_job,
                args=(pid, req),
                fields={"cancellable": True},
            )
        except jobs.ProjectBusyError as exc:
            raise HTTPException(
                409, t("该项目已有任务正在运行：{title}", title=exc.job.get("title"))
            ) from exc
    try:
        return inject_ops.preview_inject(
            pid, mode=req.mode, out_dir=req.out_dir, options=req.options
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/inject/operations")
def inject_operations(pid: int, limit: int = 20):
    _project_dict(pid)
    return {"operations": inject_ops.list_operations(pid, limit=limit)}


@router.post("/{pid}/inject/operations/{op_id}/rollback")
def inject_operation_rollback(pid: int, op_id: int, req: RollbackReq | None = None):
    _project_dict(pid)
    try:
        return inject_ops.rollback_operation(pid, op_id, force=bool(req and req.force))
    except inject_ops.RollbackConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/inject")
def inject(pid: int, req: InjectReq):
    _project_dict(pid)
    if req.background:
        try:
            return jobs.start_job(
                pid,
                "inject_execute",
                t("执行回填"),
                _run_inject_job,
                args=(pid, req),
                fields={"cancellable": False},
            )
        except jobs.ProjectBusyError as exc:
            raise HTTPException(
                409, t("该项目已有任务正在运行：{title}", title=exc.job.get("title"))
            ) from exc
    try:
        return inject_ops.execute_inject(
            pid,
            mode=req.mode,
            out_dir=req.out_dir,
            options=req.options,
            preview_id=req.preview_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/export")
def export(pid: int, format: str = "json", lang_column: str = "zh_TW"):
    _project_dict(pid)
    rows = db.query(
        """SELECT kind,file,json_path,context,source,translation,status
                       FROM entries WHERE project_id=? ORDER BY id""",
        (pid,),
    )
    for r in rows:
        r["context"] = json.loads(r["context"] or "{}")
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            ["id", "kind", "file", "json_path", "context", "source", "translation", "status"]
        )
        for i, r in enumerate(rows, 1):
            w.writerow(
                [
                    i,
                    r["kind"],
                    r["file"],
                    r["json_path"],
                    json.dumps(r["context"], ensure_ascii=False),
                    r["source"],
                    r["translation"],
                    r["status"],
                ]
            )
        return Response(
            content="\ufeff" + buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="project_{pid}.csv"'},
        )
    if format == "mtool":
        # MTool 翻译缓存格式：{"原文": "译文", ...}；只含已有译文的条目，相同原文去重
        pairs = {}
        for r in rows:
            if r["translation"].strip():
                pairs[r["source"]] = r["translation"]
        return Response(
            content=json.dumps(pairs, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="project_{pid}_mtool.json"'},
        )
    if format == "hendrix":
        project = _project_dict(pid)
        if not project["engine"].startswith("rpgmaker-"):
            raise HTTPException(400, t("Hendrix CSV 仅支持 RPG Maker MV/MZ 项目"))
        if lang_column not in hendrix.TRANSLATION_COLUMNS:
            raise HTTPException(400, t("不支持的译文列: {lang_column}", lang_column=lang_column))
        content, _ = hendrix.build_export(rows, lang_column)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="project_{pid}_game_messages.csv"'
            },
        )
    return {"project_id": pid, "count": len(rows), "entries": rows}
