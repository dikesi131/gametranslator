"""项目 QA 检查 API。"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from backend.i18n import t

from .. import db, qa

router = APIRouter(prefix="/api/projects", tags=["qa"])


def _project(pid: int):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, t("项目不存在"))
    return p


@router.get("/{pid}/qa")
def qa_run(
    pid: int,
    category: str | None = None,
    severity: str | None = None,
    kind: str | None = None,
    file: str | None = None,
    include_untranslated: bool = False,
    include_skipped: bool = False,
    limit: int = 200,
    offset: int = 0,
):
    _project(pid)
    data = qa.analyze(
        pid,
        include_untranslated=include_untranslated,
        include_skipped=include_skipped,
        kind=kind,
        file=file,
        category=category,
        severity=severity,
    )
    items = data["items"]
    limit = max(1, min(int(limit), 1000))
    offset = max(0, int(offset))
    data["total"] = len(items)
    data["limit"] = limit
    data["offset"] = offset
    data["items"] = items[offset : offset + limit]
    return data


@router.get("/{pid}/qa/export")
def qa_export(
    pid: int,
    category: str | None = None,
    severity: str | None = None,
    kind: str | None = None,
    file: str | None = None,
    include_untranslated: bool = False,
    include_skipped: bool = False,
):
    _project(pid)
    data = qa.analyze(
        pid,
        include_untranslated=include_untranslated,
        include_skipped=include_skipped,
        kind=kind,
        file=file,
        category=category,
        severity=severity,
    )
    return Response(
        content=qa.to_csv(data["items"]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="project_{pid}_qa.csv"'},
    )
