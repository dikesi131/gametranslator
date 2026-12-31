"""导出脱敏诊断包（环境、设置、日志、任务与回填摘要）。"""

from __future__ import annotations

import io
import json
import platform
import sys
import zipfile
from datetime import datetime

from fastapi import APIRouter
from fastapi.responses import Response

from .. import __version__, db, jobs, logging_config, paths, secrets

router = APIRouter(prefix="/api/diagnostics", tags=["diagnostics"])


def build_diagnostics_zip() -> bytes:
    cfg = db.get_settings()
    secret_present = bool(cfg.pop("llm_api_key", ""))
    projects = db.query("SELECT engine FROM projects")
    engines: dict[str, int] = {}
    for row in projects:
        engines[row["engine"]] = engines.get(row["engine"], 0) + 1
    db_file = paths.db_path()
    manifest = {
        "app_version": __version__,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "data_dir": str(paths.data_root()),
        "config_path": str(db.CONFIG_PATH),
        "db_exists": db_file.is_file(),
        "db_size": db_file.stat().st_size if db_file.is_file() else 0,
        "project_count": len(projects),
        "project_engines": engines,
        "secret_storage": secrets.storage_backend(),
        "llm_api_key_present": secret_present,
    }

    task_rows = []
    for job in jobs.list_jobs()[:50]:
        task_rows.append(
            {
                "id": job.get("id"),
                "project_id": job.get("project_id"),
                "kind": job.get("kind"),
                "title": job.get("title"),
                "status": job.get("status"),
                "stage": job.get("stage"),
                "done": job.get("done"),
                "total": job.get("total"),
                "error": logging_config.redact_text(job.get("error") or ""),
                "created_at": job.get("created_at"),
                "finished_at": job.get("finished_at"),
            }
        )
    op_rows = db.query(
        """SELECT id,project_id,mode,status,entries_applied,created_at,finished_at,
                  verify_json,errors_json
           FROM inject_operations ORDER BY id DESC LIMIT 50"""
    )
    for row in op_rows:
        row["errors_json"] = logging_config.redact_text(row.get("errors_json") or "[]")
        row["verify_json"] = logging_config.redact_text(row.get("verify_json") or "{}")

    files = {
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
        "settings_redacted.json": json.dumps(cfg, ensure_ascii=False, indent=2),
        "tasks.json": json.dumps(task_rows, ensure_ascii=False, indent=2),
        "inject_operations.json": json.dumps(op_rows, ensure_ascii=False, indent=2),
        "logs/translator.log": logging_config.read_recent_log(),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


@router.get("/export")
def export_diagnostics():
    data = build_diagnostics_zip()
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="translator-diagnostics.zip"'},
    )
