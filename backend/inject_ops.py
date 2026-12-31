"""回填操作：预览（沙箱生成）、自动备份、执行后验证、历史与一键回滚。"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from . import db, engines, paths

BACKUP_NAME = "backups"


def _project(pid: int) -> dict:
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise ValueError("项目不存在")
    return p


def _rows(pid: int) -> list[dict]:
    rows = db.query(
        """SELECT kind,file,json_path,source,translation FROM entries
           WHERE project_id=? AND translation!=''""",
        (pid,),
    )
    if not rows:
        raise ValueError("没有任何已翻译条目，无法回填")
    return rows


def _changed_entries(rows: list[dict]) -> list[dict]:
    out = []
    for e in rows:
        tr = (e.get("translation") or "").strip()
        if not tr or tr == (e.get("source") or "").strip():
            continue
        out.append(e)
    return out


def _norm_rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _mapping_context(engine: str, game_dir: Path, options: dict, mode: str):
    game = game_dir.resolve()
    if engine.startswith("rpgmaker"):
        from .engines.rpgmaker.mv_mz import find_data_dir

        data_dir = Path(find_data_dir(game)).resolve()
        prefix = _norm_rel(data_dir, game)

        def map_rel(rel: str):
            if rel.startswith("data/"):
                rest = rel[5:]
                return f"{prefix}/{rest}" if prefix else rest
            return rel

        return map_rel, {"prefix": prefix}

    if engine == "pgmmv":
        return (lambda rel: rel), {}

    if engine == "godot":
        from .engines.godot.adapter import GodotAdapter

        pck = GodotAdapter.find_pck(game)
        pck_rel = _norm_rel(pck, game) if pck else ""

        def map_rel(rel: str):
            if mode == "game" and rel == "安装说明.txt":
                return None
            if pck is not None and Path(rel).name == Path(pck.name).name:
                return pck_rel
            return rel

        return map_rel, {"pck_rel": pck_rel}

    if engine == "tyrano":
        from .engines.tyrano.adapter import TyranoAdapter

        found = TyranoAdapter.find_root(game)
        if not found:
            return (lambda rel: rel), {}
        root, info = found
        asar_src = info["asar"] if (info["asar"] and not info["data_dir"]) else None
        if asar_src:
            asar_rel = _norm_rel(Path(asar_src), game)

            def map_rel(rel: str):
                if rel == "安装说明.txt":
                    return None
                if Path(rel).name == Path(asar_src).name:
                    return asar_rel
                return rel if mode == "patch" else None

            return map_rel, {"asar_rel": asar_rel}
        app_root = info["app_dir"] or (info["data_dir"].parent if info["data_dir"] else root)
        app_rel = _norm_rel(Path(app_root), game)

        def map_rel(rel: str):
            if mode == "game" and rel == "安装说明.txt":
                return None
            clean = rel[4:] if rel.startswith("app/") else rel
            return f"{app_rel}/{clean}" if app_rel else clean

        return map_rel, {"app_rel": app_rel}

    if engine.startswith("unity"):
        return (lambda rel: rel), {}
    return (lambda rel: rel), {}


def _entry_counts(engine: str, rows: list[dict], ctx_info: dict, asar: bool = False):
    changed = _changed_entries(rows)
    counts: dict[str, int] = {}

    def add(key: str, n: int) -> None:
        if key:
            counts[key] = counts.get(key, 0) + n

    if engine.startswith("rpgmaker"):
        prefix = ctx_info.get("prefix", "")
        for e in changed:
            rel = f"{prefix}/{e['file']}" if prefix else e["file"]
            add(rel, 1)
    elif engine == "pgmmv":
        add("Resources/data/project.json", len(changed))
    elif engine == "godot":
        add(ctx_info.get("pck_rel", ""), len(changed))
    elif engine == "tyrano":
        if asar:
            add(ctx_info.get("asar_rel", ""), len(changed))
        else:
            app_rel = ctx_info.get("app_rel", "")
            for e in changed:
                rel = f"{app_rel}/{e['file']}" if app_rel else e["file"]
                add(rel, 1)
    else:
        # Unity / 其他：无法精确按文件拆分时把总数记到首个文件
        add("__total__", len(changed))
    return counts


def _preview_internal(pid: int, mode: str, out_dir: str | None, options: dict | None):
    project = _project(pid)
    rows = _rows(pid)
    engine = project["engine"]
    game_dir = Path(project["game_dir"])
    options = dict(options or {})
    if mode == "game" and engine == "tyrano" and options.get("layout") == "dir":
        options["layout"] = "asar"
    adapter = engines.get_adapter(engine)
    tmp = Path(tempfile.mkdtemp(prefix="gt-inject-preview-"))
    temp_out = tmp / "out"
    try:
        result = adapter.inject(game_dir, rows, out_dir=temp_out, mode="patch", options=options)
        map_rel, ctx_info = _mapping_context(engine, game_dir, options, mode)
        counts = _entry_counts(engine, rows, ctx_info, asar=bool(ctx_info.get("asar_rel")))
        temp_files = [p for p in sorted(temp_out.rglob("*")) if p.is_file()]
        files = []
        target_seen = set()
        for fp in temp_files:
            patch_rel = fp.relative_to(temp_out).as_posix()
            target_rel = map_rel(patch_rel)
            if not target_rel:
                continue
            target = (game_dir / target_rel).resolve()
            existed = target.is_file()
            before_size = target.stat().st_size if existed else 0
            after_bytes = fp.read_bytes()
            if not existed:
                action = "new"
            else:
                action = "unchanged" if target.read_bytes() == after_bytes else "modified"
            entries = counts.get(target_rel, 0)
            if not entries and "__total__" in counts:
                remaining = [k for k in counts if k != "__total__"]
                entries = counts["__total__"] if not files and not remaining else 0
            files.append(
                {
                    "path": target_rel,
                    "target_path": target_rel,
                    "patch_path": patch_rel,
                    "action": action,
                    "entries": entries,
                    "size_before": before_size,
                    "size_after": len(after_bytes),
                }
            )
            target_seen.add(target_rel)
        # 兜底：adapter 返回了 files_target / targets（未来扩展）
        for extra in result.get("files_target") or []:
            rel = extra.get("path") if isinstance(extra, dict) else str(extra)
            if rel and rel not in target_seen:
                target = (game_dir / rel).resolve()
                existed = target.is_file()
                files.append(
                    {
                        "path": rel,
                        "target_path": rel,
                        "patch_path": "",
                        "action": "modified" if existed else "new",
                        "entries": 0,
                        "size_before": target.stat().st_size if existed else 0,
                        "size_after": 0,
                    }
                )
        summary = {
            "files": len(files),
            "new": sum(1 for f in files if f["action"] == "new"),
            "modified": sum(1 for f in files if f["action"] == "modified"),
            "unchanged": sum(1 for f in files if f["action"] == "unchanged"),
        }
        preview = {
            "mode": mode,
            "out_dir": out_dir or "",
            "entries_applied": int(result.get("entries_applied") or 0),
            "files": files,
            "errors": list(result.get("errors") or []),
            "warnings": list(result.get("warnings") or []),
            "strategies": result.get("strategies") or {},
            "summary": summary,
        }
        return preview, result, rows, project
    except Exception:
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def preview_inject(pid: int, mode: str = "patch", out_dir: str | None = None, options=None) -> dict:
    preview, _result, _rows, _project = _preview_internal(pid, mode, out_dir, options)
    return preview


def _verify(engine: str, root: Path, result: dict, mode: str) -> dict:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    errors = list(result.get("errors") or [])
    check("adapter_errors", not errors, "；".join(errors[:5]))
    written = [Path(p) for p in result.get("files_written") or []]
    existing_written = 0
    for p in written:
        candidates = [p]
        if not p.is_absolute():
            candidates.append(root / p)
        if not any(c.is_file() and c.stat().st_size > 0 for c in candidates):
            # 绝对路径可能位于输出根之外；在 root 下按文件名兜底查找
            matches = list(root.rglob(p.name)) if p.name and root.is_dir() else []
            if any(m.is_file() and m.stat().st_size > 0 for m in matches):
                existing_written += 1
        else:
            existing_written += 1
    if written:
        check(
            "files_written", existing_written == len(written), f"{existing_written}/{len(written)}"
        )
    if engine.startswith("rpgmaker"):
        try:
            from .engines.rpgmaker.mv_mz import find_data_dir

            data_dir = root / "data" if mode == "patch" else Path(find_data_dir(root))
            if mode == "patch" and not data_dir.is_dir() and (root / "www" / "data").is_dir():
                data_dir = root / "www" / "data"
            files = sorted(data_dir.glob("*.json")) if data_dir.is_dir() else []
            for fp in files:
                if fp.name in ("System.json",) or not fp.name.endswith(".json"):
                    continue
                json.loads(fp.read_text(encoding="utf-8"))
            check("json_parse", True, f"{len(files)} 个 JSON 文件可解析")
        except Exception as exc:
            check("json_parse", False, str(exc)[:300])
    elif engine == "pgmmv":
        try:
            target = root / "Resources" / "data" / "project.json"
            json.loads(target.read_text(encoding="utf-8"))
            check("project_json", True, "project.json 可解析")
        except Exception as exc:
            check("project_json", False, str(exc)[:300])
    elif engine == "godot":
        try:
            from .engines.godot import pck
            from .engines.godot.adapter import GodotAdapter

            pck_path = GodotAdapter.find_pck(root)
            if pck_path is None:
                raise ValueError("未找到 PCK")
            arch = pck.parse_pck(pck_path)
            check("pck_parse", True, f"{len(arch.entries)} 个条目")
        except Exception as exc:
            check("pck_parse", False, str(exc)[:300])
    elif engine == "tyrano":
        try:
            from .engines.tyrano import asar
            from .engines.tyrano.adapter import TyranoAdapter

            found = TyranoAdapter.find_root(root)
            if found and found[1].get("asar") and not found[1].get("data_dir"):
                files = asar.list_files(found[1]["asar"])
                check("asar_parse", bool(files), f"{len(files)} 个文件")
            else:
                check("tyrano_files", bool(result.get("files_written")), "输出文件已生成")
        except Exception as exc:
            check("asar_parse", False, str(exc)[:300])
    elif engine.startswith("unity"):
        try:
            auto = list(root.rglob("_AutoGeneratedTranslations.txt"))
            if "autotranslator" in (result.get("strategies") or {}):
                check(
                    "autotranslator",
                    bool(auto and auto[0].stat().st_size > 0),
                    str(auto[0]) if auto else "",
                )
            check("unity_files", True, f"{len(written)} 个输出")
        except Exception as exc:
            check("unity_files", False, str(exc)[:300])
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def _db_operation_row(op_id: int) -> dict:
    row = db.query_one("SELECT * FROM inject_operations WHERE id=?", (op_id,))
    if not row:
        raise ValueError("回填操作记录不存在")
    for key in ("options_json", "files_json", "verify_json", "errors_json"):
        try:
            row[key[:-5]] = json.loads(row.get(key) or "null")
        except ValueError:
            row[key[:-5]] = {} if key in ("options_json", "verify_json") else []
    return row


def list_operations(pid: int, limit: int = 20) -> list[dict]:
    rows = db.query(
        "SELECT id FROM inject_operations WHERE project_id=? ORDER BY id DESC LIMIT ?",
        (pid, max(1, min(int(limit), 100))),
    )
    return [_db_operation_row(r["id"]) for r in rows]


def _backup_targets(
    pid: int, op_id: int, game_dir: Path, files: list[dict]
) -> tuple[str, list[dict]]:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = paths.backups_root() / BACKUP_NAME / f"project_{pid}" / f"op_{op_id}_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for item in files:
        rel = item["target_path"]
        src = (game_dir / rel).resolve()
        try:
            src.relative_to(game_dir.resolve())
        except ValueError:
            continue
        entry = {"rel_path": rel, "existed": src.is_file(), "backup_file": "", "size": 0}
        if src.is_file():
            dest = backup_dir / "files" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            entry.update(
                {
                    "backup_file": str(dest.relative_to(backup_dir)),
                    "size": src.stat().st_size,
                    "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                }
            )
        manifest.append(entry)
    (backup_dir / "manifest.json").write_text(
        json.dumps(
            {"project_id": pid, "op_id": op_id, "files": manifest}, ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )
    return str(backup_dir), manifest


def execute_inject(
    pid: int,
    mode: str = "patch",
    out_dir: str | None = None,
    options: dict | None = None,
) -> dict:
    preview, _preview_result, rows, project = _preview_internal(pid, mode, out_dir, options)
    engine = project["engine"]
    game_dir = Path(project["game_dir"])
    adapter = engines.get_adapter(engine)
    if mode == "patch":
        target_out = Path(out_dir) if out_dir else game_dir.parent / "translated" / project["name"]
    else:
        target_out = game_dir
    options = dict(options or {})
    if mode == "game" and engine == "tyrano" and options.get("layout") == "dir":
        options["layout"] = "asar"

    cur = db.execute(
        """INSERT INTO inject_operations
           (project_id,mode,status,options_json,out_dir,entries_applied,files_json,created_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (
            pid,
            mode,
            "running",
            json.dumps(options, ensure_ascii=False),
            str(target_out),
            int(preview.get("entries_applied") or 0),
            json.dumps(preview.get("files") or [], ensure_ascii=False),
            db.now(),
        ),
    )
    op_id = cur.lastrowid
    backup_dir = ""
    if mode == "game":
        backup_dir, _manifest = _backup_targets(pid, op_id, game_dir, preview.get("files") or [])
        db.execute("UPDATE inject_operations SET backup_dir=? WHERE id=?", (backup_dir, op_id))

    status = "succeeded"
    errors = list(preview.get("errors") or [])
    result: dict = {}
    try:
        result = adapter.inject(
            game_dir,
            rows,
            out_dir=target_out if mode == "patch" else None,
            mode=mode,
            options=options,
        )
        errors = list(result.get("errors") or [])
        verify = _verify(engine, target_out, result, mode)
        if not verify["ok"]:
            status = "verification_failed"
    except Exception as exc:
        errors = [*errors, str(exc)]
        verify = {"ok": False, "checks": [{"name": "execute", "ok": False, "detail": str(exc)}]}
        status = "failed"
        # 直接覆盖模式异常时自动回滚备份
        if mode == "game" and backup_dir:
            try:
                rollback_operation(pid, op_id, _internal=True)
                status = "rolled_back"
            except Exception as rollback_exc:
                errors.append(f"自动回滚失败: {rollback_exc}")
    db.execute(
        """UPDATE inject_operations SET status=?, entries_applied=?, files_json=?,
           verify_json=?, errors_json=?, finished_at=? WHERE id=?""",
        (
            status,
            int(result.get("entries_applied") or preview.get("entries_applied") or 0),
            json.dumps(
                {
                    "preview": preview.get("files") or [],
                    "written": result.get("files_written") or [],
                },
                ensure_ascii=False,
            ),
            json.dumps(verify, ensure_ascii=False),
            json.dumps(errors, ensure_ascii=False),
            db.now(),
            op_id,
        ),
    )
    if status == "failed":
        # 让调用方得到可读错误；API 层转换 HTTP 400
        detail = "；".join(errors[:3]) or "回填失败"
        raise ValueError(f"回填失败: {detail}")
    result["operation_id"] = op_id
    result["status"] = status
    result["verify"] = verify
    result["errors"] = errors
    result["backup"] = backup_dir
    result["preview"] = preview
    return result


def rollback_operation(pid: int, op_id: int, _internal: bool = False) -> dict:
    row = _db_operation_row(op_id)
    if int(row["project_id"]) != int(pid):
        raise ValueError("操作记录不属于该项目")
    if not _internal and row["mode"] != "game":
        raise ValueError("补丁目录模式不需要回滚到游戏；可删除输出目录")
    backup_dir = Path(row.get("backup_dir") or "")
    manifest_path = backup_dir / "manifest.json"
    if not backup_dir.is_dir() or not manifest_path.is_file():
        raise ValueError("该操作没有可用的游戏文件备份")
    project = _project(pid)
    game_dir = Path(project["game_dir"]).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")).get("files") or []
    # 回滚前为当前受影响文件创建安全快照
    safety_dir = backup_dir / "rollback_safety"
    safety_dir.mkdir(parents=True, exist_ok=True)
    restored = []
    for entry in manifest:
        rel = entry["rel_path"]
        target = (game_dir / rel).resolve()
        try:
            target.relative_to(game_dir)
        except ValueError:
            continue
        if target.is_file():
            dest = safety_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, dest)
        if entry.get("existed"):
            backup_file = backup_dir / entry["backup_file"]
            if not backup_file.is_file():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".rollback.tmp")
            shutil.copy2(backup_file, tmp)
            tmp.replace(target)
        elif target.is_file():
            target.unlink()
        restored.append(rel)
    verify = {
        "ok": True,
        "checks": [{"name": "rollback", "ok": True, "detail": f"恢复 {len(restored)} 个文件"}],
    }
    db.execute(
        "UPDATE inject_operations SET status=?, verify_json=?, finished_at=? WHERE id=?",
        ("rolled_back", json.dumps(verify, ensure_ascii=False), db.now(), op_id),
    )
    return {
        "ok": True,
        "operation_id": op_id,
        "restored": restored,
        "backup_dir": str(backup_dir),
        "safety_dir": str(safety_dir),
    }
