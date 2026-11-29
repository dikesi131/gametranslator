"""批量机翻任务：后台线程执行，内存记录进度（本地单用户工具，无需任务队列）。

流程：选条目 → 翻译记忆(TM)精确命中直接采用 → 其余按 batch 并发调用 LLM →
结果写库(status='mt') 并入 TM；前端轮询 status 接口显示进度。
"""

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db
from ..translate.openai_compat import OpenAICompatTranslator

router = APIRouter(prefix="/api", tags=["translate"])

JOBS: dict = {}
JOBS_LOCK = threading.Lock()


class TranslateReq(BaseModel):
    ids: list[int] | None = None  # 指定条目；为空则按下面条件全项目筛选
    only_untranslated: bool = True  # 只翻 translation 为空的
    include_mt: bool = False  # 连同 status='mt' 的一并重翻
    provider: dict | None = None  # 临时覆盖 LLM 配置（不保存到设置）


def _fetch_by_ids(ids):
    """按 id 批量取条目（分块避免超出 SQLite 参数上限）"""
    rows = []
    for i in range(0, len(ids), 500):
        part = ids[i : i + 500]
        marks = ",".join("?" * len(part))
        rows += db.query(f"SELECT * FROM entries WHERE id IN ({marks}) ORDER BY id", tuple(part))
    return rows


def _base_conds(req):
    """翻译范围筛选条件（选取与跳过统计共用）"""
    conds = ["project_id=?"]
    if req.include_mt:
        conds.append("(translation='' OR status='mt')")
    elif req.only_untranslated:
        conds.append("translation=''")
    return conds


def _select_entries(pid, req, skip_kinds=()):
    if req.ids:
        # 显式勾选条目：用户意图优先，不做跳过分类过滤
        return [r for r in _fetch_by_ids(req.ids) if r["project_id"] == pid]
    conds = _base_conds(req)
    args = [pid]
    if skip_kinds:
        conds.append(f"kind NOT IN ({','.join('?' * len(skip_kinds))})")
        args.extend(skip_kinds)
    return db.query(f"SELECT * FROM entries WHERE {' AND '.join(conds)} ORDER BY id", args)


def _count_skipped(pid, req, skip_kinds):
    """统计被跳过分类排除掉的待翻条目数（用于前端提示）"""
    if req.ids or not skip_kinds:
        return 0
    conds = _base_conds(req)
    conds.append(f"kind IN ({','.join('?' * len(skip_kinds))})")
    args = [pid, *skip_kinds]
    return db.query_one(f"SELECT COUNT(*) AS c FROM entries WHERE {' AND '.join(conds)}", args)["c"]


@router.post("/projects/{pid}/translate")
def start_translate(pid: int, req: TranslateReq):
    if not db.query_one("SELECT id FROM projects WHERE id=?", (pid,)):
        raise HTTPException(404, "项目不存在")
    with JOBS_LOCK:
        job = JOBS.get(pid)
        if job and job.get("running"):
            raise HTTPException(409, "该项目已有翻译任务在运行")
    cfg = db.get_settings()
    provider = dict(cfg)
    if req.provider:
        provider.update({k: v for k, v in req.provider.items() if v not in (None, "")})
    if not (provider.get("llm_base_url") and provider.get("llm_model")):
        raise HTTPException(400, "请先在【设置】中配置 LLM Base URL 与模型名")

    # 批量机翻跳过分类（设置页可配；显式 ids 时不生效）
    skip_kinds = tuple(
        k.strip() for k in str(provider.get("skip_kinds") or "").split(",") if k.strip()
    )
    rows = _select_entries(pid, req, skip_kinds)
    skipped = _count_skipped(pid, req, skip_kinds)
    if not rows:
        return {
            "total": 0,
            "done": 0,
            "failed": 0,
            "tm_hits": 0,
            "skipped": skipped,
            "running": False,
            "message": "没有符合条件的条目",
        }

    job = {
        "project_id": pid,
        "total": len(rows),
        "done": 0,
        "failed": 0,
        "tm_hits": 0,
        "skipped": skipped,
        "running": True,
        "cancel": False,
        "started_at": db.now(),
        "finished_at": None,
        "error": None,
        "last_error": None,
    }
    with JOBS_LOCK:
        JOBS[pid] = job
    threading.Thread(
        target=_run_job, args=(pid, [r["id"] for r in rows], provider), daemon=True
    ).start()
    return job


@router.get("/projects/{pid}/translate/status")
def translate_status(pid: int):
    job = JOBS.get(pid)
    return job or {
        "running": False,
        "total": 0,
        "done": 0,
        "failed": 0,
        "tm_hits": 0,
        "error": None,
        "last_error": None,
    }


@router.post("/projects/{pid}/translate/stop")
def translate_stop(pid: int):
    job = JOBS.get(pid)
    if job and job.get("running"):
        job["cancel"] = True
        return {"ok": True}
    return {"ok": False}


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


def _run_job(pid, entry_ids, provider):
    job = JOBS[pid]
    try:
        rows = _fetch_by_ids(entry_ids)

        # 1) 翻译记忆精确命中
        remaining = []
        for r in rows:
            hit = db.get_tm(r["source"])
            if hit and not r["translation"]:
                db.execute(
                    "UPDATE entries SET translation=?, status='mt', updated_at=? WHERE id=?",
                    (hit, db.now(), r["id"]),
                )
                job["tm_hits"] += 1
                job["done"] += 1
            else:
                remaining.append(r)

        if job["cancel"] or not remaining:
            return

        # 2) LLM 批量翻译（工作线程只做 HTTP，写库集中在本线程）
        translator = OpenAICompatTranslator(
            base_url=provider["llm_base_url"],
            api_key=provider.get("llm_api_key", ""),
            model=provider["llm_model"],
            temperature=float(provider.get("llm_temperature") or 0.3),
            system_prompt=provider.get("system_prompt") or None,
            src_lang=provider.get("src_lang", "日语"),
            tgt_lang=provider.get("tgt_lang", "简体中文"),
        )
        glossary = [(g["term"], g["translation"]) for g in db.glossary_for(pid)]
        batch_size = max(1, int(provider.get("batch_size") or 10))
        concurrency = max(1, int(provider.get("concurrency") or 3))

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {}
            for batch in _chunks(remaining, batch_size):
                futures[
                    pool.submit(
                        translator.translate_batch,
                        [(e["id"], e["source"]) for e in batch],
                        glossary,
                    )
                ] = batch
            for fut in as_completed(futures):
                if job["cancel"]:
                    for f in futures:
                        f.cancel()
                    break
                batch = futures[fut]
                try:
                    result = fut.result()
                except Exception as exc:
                    job["failed"] += len(batch)
                    job["last_error"] = str(exc)[:500]
                    continue
                src_by_id = {e["id"]: e["source"] for e in batch}
                for eid, text in result.items():
                    if not str(text).strip():
                        job["failed"] += 1
                        continue
                    db.execute(
                        "UPDATE entries SET translation=?, status='mt', updated_at=? WHERE id=?",
                        (str(text), db.now(), eid),
                    )
                    if eid in src_by_id:
                        db.upsert_tm(src_by_id[eid], str(text))
                    job["done"] += 1
    except Exception as exc:
        job["error"] = str(exc)[:1000]
    finally:
        job["running"] = False
        job["finished_at"] = db.now()
