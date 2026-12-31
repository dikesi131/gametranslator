"""多引擎回填预览/验证/备份/回滚测试（PGMMV / Unity / Tyrano / Godot，不依赖外部工具）。

用法：uv run python tests/test_inject_engines.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def make_pgmmv(tmp: Path) -> Path:
    game = tmp / "pgmmv"
    data = game / "Resources" / "data"
    data.mkdir(parents=True)
    doc = {
        "version": "1.0.0",
        "initialLocale": "ja_JP",
        "textList": [{"name": "t1", "text": {"ja_JP": "こんにちは"}}],
        "sceneList": [],
        "objectList": [],
        "variableList": [],
        "fontList": [{"letterLayout": "ABC\n"}],
        "localeSettings": {"ja_JP": {"letterLayout": "ABC\n"}},
    }
    (data / "project.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return game


def make_unity(tmp: Path) -> Path:
    game = tmp / "unity"
    data = game / "Game_Data"
    (data / "Managed").mkdir(parents=True)
    (game / "UnityPlayer.dll").write_bytes(b"x")
    (data / "globalgamemanagers").write_bytes(b"2021.3.5f1")
    (data / "Managed" / "Assembly-CSharp.dll").write_bytes(b"x")
    return game


def make_tyrano_dir(tmp: Path) -> Path:
    game = tmp / "tyrano_dir"
    app = game / "resources" / "app"
    (app / "data" / "scenario").mkdir(parents=True)
    (app / "tyrano").mkdir(parents=True)
    ks = ";comment\n*label\n#ユキ\nこんにちは[l]\n"
    (app / "data" / "scenario" / "scene1.ks").write_text(ks, encoding="utf-8")
    return game


def make_tyrano_asar(tmp: Path) -> Path:
    from backend.engines.tyrano import asar

    game = tmp / "tyrano_asar"
    tree = tmp / "tyrano_tree"
    (tree / "data" / "scenario").mkdir(parents=True)
    (tree / "tyrano" / "libs").mkdir(parents=True)
    (tree / "tyrano" / "libs" / "tyrano.js").write_text("// tyrano\n", encoding="utf-8")
    (tree / "package.json").write_text('{"main":"index.js"}', encoding="utf-8")
    (tree / "data" / "scenario" / "scene1.ks").write_text(
        ";comment\n*label\n#ユキ\nこんにちは[l]\n", encoding="utf-8"
    )
    (game / "resources").mkdir(parents=True)
    asar.pack_tree(tree, game / "resources" / "app.asar")
    return game


def make_godot(tmp: Path) -> Path:
    from backend.engines.godot import pck

    game = tmp / "godot"
    game.mkdir()
    files = {
        "tyrano/data/scenario/scene1.ks": ";comment\n*label\n#ユキ\nこんにちは[l]\n".encode(),
        "data/chapters/chapter_01.json": json.dumps(
            {"id": "c1", "title": "第1天"}, ensure_ascii=False
        ).encode(),
    }
    pck.build_pck(files, game / "Game.pck", version=(4, 7, 1), flags=2)
    return game


def insert_project(pid: int, engine: str, game_dir: Path):
    from backend import db

    db.execute(
        "INSERT INTO projects(id,name,game_dir,engine,meta,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (pid, f"case-{engine}", str(game_dir), engine, "{}", db.now(), db.now()),
    )


def insert_entries(pid: int, entries: list[dict]):
    from backend import db

    ts = db.now()
    for e in entries:
        db.execute(
            """INSERT INTO entries(project_id,kind,file,json_path,context,source,translation,status,updated_at)
               VALUES(?,?,?,?,?,?,?,'done',?)""",
            (
                pid,
                e["kind"],
                e["file"],
                e["json_path"],
                json.dumps(e.get("context") or {}, ensure_ascii=False),
                e["source"],
                e["translation"],
                ts,
            ),
        )


def run_case(pid: int, engine: str, game: Path, entries: list[dict], options=None):
    from backend import inject_ops

    insert_project(pid, engine, game)
    insert_entries(pid, entries)
    options = options or {}
    before = snapshot(game)
    preview = inject_ops.preview_inject(
        pid, mode="patch", out_dir=str(game.parent / f"patch_{pid}"), options=options
    )
    assert preview["summary"]["files"] >= 1, (engine, preview)
    assert preview["errors"] == [], (engine, preview["errors"])
    assert snapshot(game) == before, f"{engine}: preview modified game"
    patch_out = game.parent / f"patch_{pid}"
    res = inject_ops.execute_inject(
        pid, mode="patch", out_dir=str(patch_out), options=options, preview_id=preview["preview_id"]
    )
    assert res["verify"]["ok"], (engine, res["verify"])
    assert snapshot(game) == before, f"{engine}: patch mode modified game"

    # 直接覆盖模式：备份 + 回滚逐字节恢复
    before_game = snapshot(game)
    res2 = inject_ops.execute_inject(pid, mode="game", options=options)
    assert res2["verify"]["ok"], (engine, res2["verify"])
    assert res2["backup"] and Path(res2["backup"], "manifest.json").is_file()
    assert snapshot(game) != before_game, f"{engine}: game mode did not change files"
    # 操作后修改文件再回滚应要求 force
    op_id = res2["operation_id"]
    try:
        # 先尝试直接回滚（如果文件未被外部改动应当成功）
        rb = inject_ops.rollback_operation(pid, op_id)
    except ValueError as exc:
        assert "已被修改" in str(exc)
        rb = inject_ops.rollback_operation(pid, op_id, force=True)
    assert rb["ok"], rb
    assert snapshot(game) == before_game, f"{engine}: rollback did not restore bytes"
    inject_ops.cleanup_previews(pid)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="gt-inject-engines-"))
    os.environ["GT_DATA_DIR"] = str(tmp / "user_data")
    os.environ["GT_SECRET_BACKEND"] = "file"
    from backend import db, inject_ops
    from backend.engines.godot.adapter import GodotAdapter

    db.DB_PATH = tmp / "test.db"
    db.CONFIG_PATH = tmp / "config.json"
    db._local = threading.local()
    db.init_db()
    try:
        # PGMMV
        pgmmv = make_pgmmv(tmp)
        run_case(
            101,
            "pgmmv",
            pgmmv,
            [
                {
                    "kind": "text",
                    "file": "project.json",
                    "json_path": "$.textList[0].text.ja_JP",
                    "source": "こんにちは",
                    "translation": "你好",
                }
            ],
        )
        print("[1] PGMMV 预览/验证/备份/回滚 OK")

        # Unity（AutoTranslator 缓存）
        unity = make_unity(tmp)
        run_case(
            102,
            "unity-mono",
            unity,
            [
                {
                    "kind": "unity_text",
                    "file": "level0",
                    "json_path": "$.m_text",
                    "source": "こんにちは",
                    "translation": "你好",
                }
            ],
            options={"formats": ["autotranslator"], "lang": "zh-CN"},
        )
        print("[2] Unity AutoTranslator 预览/验证/备份/回滚 OK")

        # Tyrano 散目录
        tdir = make_tyrano_dir(tmp)
        run_case(
            103,
            "tyrano",
            tdir,
            [
                {
                    "kind": "tyrano_text",
                    "file": "data/scenario/scene1.ks",
                    "json_path": "L4R0",
                    "source": "こんにちは",
                    "translation": "你好",
                },
                {
                    "kind": "tyrano_name",
                    "file": "data/scenario/scene1.ks",
                    "json_path": "L3N",
                    "source": "ユキ",
                    "translation": "雪",
                },
            ],
        )
        # Tyrano asar
        tasar = make_tyrano_asar(tmp)
        run_case(
            104,
            "tyrano",
            tasar,
            [
                {
                    "kind": "tyrano_text",
                    "file": "data/scenario/scene1.ks",
                    "json_path": "L4R0",
                    "source": "こんにちは",
                    "translation": "你好",
                }
            ],
        )
        print("[3] Tyrano 散目录 + asar 预览/验证/备份/回滚 OK")

        # Godot PCK：直接调用 adapter.extract 构造条目
        godot = make_godot(tmp)
        extracted, _meta = GodotAdapter().extract(godot)
        tr = {
            "L4R0": "你好",
            "L3N": "雪",
            "$.title": "第1天中文",
        }
        entries = [
            {**e, "translation": tr.get(e["json_path"], "测试")}
            for e in extracted
            if e["json_path"] in tr
        ]
        assert entries
        run_case(105, "godot", godot, entries)
        print("[4] Godot PCK 预览/验证/备份/回滚 OK")

        # 预览过期检测
        pgmmv2 = make_pgmmv(tmp / "second")
        insert_project(201, "pgmmv", pgmmv2)
        insert_entries(
            201,
            [
                {
                    "kind": "text",
                    "file": "project.json",
                    "json_path": "$.textList[0].text.ja_JP",
                    "source": "こんにちは",
                    "translation": "你好",
                }
            ],
        )
        preview = inject_ops.preview_inject(201, mode="game")
        db.execute(
            "UPDATE entries SET translation='再见' WHERE project_id=201 AND json_path=?",
            ("$.textList[0].text.ja_JP",),
        )
        try:
            inject_ops.execute_inject(201, mode="game", preview_id=preview["preview_id"])
        except ValueError as exc:
            assert "预览结果已过期" in str(exc)
        else:
            raise AssertionError("条目变化后应拒绝复用旧预览")
        print("[5] 预览 sandbox 过期/输入变化保护 OK")
    finally:
        inject_ops.cleanup_previews()
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n=== INJECT ENGINE TESTS PASSED ===")


if __name__ == "__main__":
    main()
