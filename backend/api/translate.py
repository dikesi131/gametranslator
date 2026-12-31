"""批量机翻任务：后台线程执行，内存记录进度（本地单用户工具，无需任务队列）。

流程：选条目 → 翻译记忆(TM)精确命中直接采用 → 其余按 batch 并发调用 LLM →
结果写库(status='mt') 并入 TM；前端轮询 status 接口显示进度。
"""

from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.i18n import t

from .. import db, jobs
from ..translate.free_web import (
    FallbackChain,
    fallback_enabled,
    is_bad_translation,
    provider_names,
)
from ..translate.openai_compat import OpenAICompatTranslator

router = APIRouter(prefix="/api", tags=["translate"])


class TranslateReq(BaseModel):
    ids: list[int] | None = None  # 指定条目；为空则按下面条件全项目筛选
    only_untranslated: bool = True  # 只翻 translation 为空的
    include_mt: bool = False  # 连同 status='mt' 的一并重翻
    provider: dict | None = None  # 临时覆盖 LLM 配置（不保存到设置）
    retry_failed: bool = False  # 重试上次翻译任务失败条目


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
        raise HTTPException(404, t("项目不存在"))
    active = jobs.find_active(pid)
    if active is not None:
        raise HTTPException(
            409, t("该项目已有任务正在运行：{kind}", kind=active.get("title") or active.get("kind"))
        )
    if req.retry_failed:
        prev = jobs.latest_job(pid, "translate")
        failed_ids = list((prev or {}).get("failed_entry_ids") or [])
        if not failed_ids:
            raise HTTPException(400, t("没有可重试的失败条目"))
        req = TranslateReq(
            ids=failed_ids,
            only_untranslated=False,
            include_mt=req.include_mt,
            provider=req.provider,
        )
    cfg = db.get_settings()
    provider = dict(cfg)
    if req.provider:
        provider.update({k: v for k, v in req.provider.items() if v not in (None, "")})
    llm_ready = bool(provider.get("llm_base_url") and provider.get("llm_model"))
    fallback_on = fallback_enabled(provider) and bool(
        provider_names(provider.get("fallback_providers"))
    )
    if not llm_ready and not fallback_on:
        raise HTTPException(
            400, t("请先在【设置】中配置 LLM Base URL 与模型名，或开启免费接口降级")
        )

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
            "fallback_done": 0,
            "fallback_failed": 0,
            "fallback_only": not llm_ready and fallback_on,
            "skipped": skipped,
            "running": False,
            "message": t("没有符合条件的条目"),
        }

    try:
        job = jobs.start_job(
            pid,
            "translate",
            "批量机翻",
            _run_job,
            total=len(rows),
            fields={
                "failed": 0,
                "tm_hits": 0,
                "fallback_done": 0,
                "fallback_failed": 0,
                "fallback_only": not llm_ready and fallback_on,
                "skipped": skipped,
                "last_error": None,
                "failed_entry_ids": [],
            },
            args=(pid, [r["id"] for r in rows], provider),
        )
    except jobs.ProjectBusyError as exc:
        raise HTTPException(
            409,
            t("该项目已有任务正在运行：{kind}", kind=exc.job.get("title") or exc.job.get("kind")),
        ) from exc
    return job


@router.get("/projects/{pid}/translate/status")
def translate_status(pid: int):
    job = jobs.latest_job(pid, "translate")
    return (
        dict(job)
        if job
        else {
            "running": False,
            "total": 0,
            "done": 0,
            "failed": 0,
            "tm_hits": 0,
            "fallback_done": 0,
            "fallback_failed": 0,
            "fallback_only": False,
            "error": None,
            "last_error": None,
        }
    )


@router.post("/projects/{pid}/translate/estimate")
def translate_estimate(pid: int, req: TranslateReq):
    if not db.query_one("SELECT id FROM projects WHERE id=?", (pid,)):
        raise HTTPException(404, t("项目不存在"))
    cfg = db.get_settings()
    provider = dict(cfg)
    if req.provider:
        provider.update({k: v for k, v in req.provider.items() if v not in (None, "")})
    skip_kinds = tuple(
        k.strip() for k in str(provider.get("skip_kinds") or "").split(",") if k.strip()
    )
    rows = _select_entries(pid, req, skip_kinds)
    skipped = _count_skipped(pid, req, skip_kinds)
    batch_size = max(1, int(provider.get("batch_size") or 10))
    concurrency = max(1, int(provider.get("concurrency") or 3))
    llm_ready = bool(provider.get("llm_base_url") and provider.get("llm_model"))
    fallback_on = fallback_enabled(provider) and bool(
        provider_names(provider.get("fallback_providers"))
    )
    return {
        "entries": len(rows),
        "chars": sum(len(str(r.get("source") or "")) for r in rows),
        "batches": (len(rows) + batch_size - 1) // batch_size if rows else 0,
        "batch_size": batch_size,
        "concurrency": concurrency,
        "skipped": skipped,
        "llm_ready": llm_ready,
        "fallback_only": not llm_ready and fallback_on,
    }


@router.post("/projects/{pid}/translate/stop")
def translate_stop(pid: int):
    job = jobs.find_active(pid, "translate")
    if job and jobs.cancel_job(job["id"]):
        return {"ok": True}
    return {"ok": False}


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


def _run_job(job_id, event, job, pid, entry_ids, provider):
    rows = _fetch_by_ids(entry_ids)
    src_lang = provider.get("src_lang", "日语")
    tgt_lang = provider.get("tgt_lang", "简体中文")

    fallback = (
        FallbackChain(names=provider.get("fallback_providers"))
        if fallback_enabled(provider)
        else None
    )

    def cancelled():
        return event.is_set() or bool(job.get("cancel"))

    def save(eid, text, source):
        db.execute(
            "UPDATE entries SET translation=?, status='mt', updated_at=? WHERE id=?",
            (str(text), db.now(), eid),
        )
        if source:
            db.upsert_tm(source, str(text))
        job["done"] += 1

    def use_fallback(items):
        if not items:
            return
        if fallback is None:
            job["failed"] += len(items)
            job.setdefault("failed_entry_ids", []).extend(e["id"] for e in items)
            return
        try:
            out = fallback.translate_batch(
                [(e["id"], e["source"]) for e in items], src_lang, tgt_lang
            )
        except Exception as exc:
            job["last_error"] = str(exc)[:500]
            out = {}
        for entry in items:
            text = out.get(entry["id"])
            if text and not is_bad_translation(entry["source"], text):
                save(entry["id"], text, entry["source"])
                job["fallback_done"] += 1
            else:
                job["failed"] += 1
                job["fallback_failed"] += 1
                job.setdefault("failed_entry_ids", []).append(entry["id"])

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

    if cancelled() or not remaining:
        return

    batch_size = max(1, int(provider.get("batch_size") or 10))
    concurrency = max(1, int(provider.get("concurrency") or 3))
    llm_ready = bool(provider.get("llm_base_url") and provider.get("llm_model"))

    # 2) 未配置 LLM：直接走免费接口
    if not llm_ready:
        job["fallback_only"] = True
        for batch in _chunks(remaining, batch_size):
            if cancelled():
                break
            use_fallback(batch)
        return

    # 3) LLM 批量翻译（工作线程只做 HTTP，写库集中在本线程）；失败/拒译再降级
    translator = OpenAICompatTranslator(
        base_url=provider["llm_base_url"],
        api_key=provider.get("llm_api_key", ""),
        model=provider["llm_model"],
        temperature=float(provider.get("llm_temperature") or 0.3),
        system_prompt=provider.get("system_prompt") or None,
        src_lang=src_lang,
        tgt_lang=tgt_lang,
    )
    glossary = [(g["term"], g["translation"]) for g in db.glossary_for(pid)]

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
            if cancelled():
                for f in futures:
                    f.cancel()
                break
            batch = futures[fut]
            try:
                result = fut.result()
            except Exception as exc:
                job["last_error"] = str(exc)[:500]
                use_fallback(batch)
                continue
            bad = []
            for entry in batch:
                text = result.get(entry["id"])
                if text is None or is_bad_translation(entry["source"], str(text)):
                    bad.append(entry)
                    continue
                save(entry["id"], str(text), entry["source"])
            if bad:
                use_fallback(bad)
