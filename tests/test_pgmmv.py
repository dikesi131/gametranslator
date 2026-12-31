"""PGMMV（Pixel Game Maker MV）引擎适配器测试。

自动拉起隔离后端实例。覆盖：引擎识别、locale 文本提取、回填（明文 project.json +
letterLayout 自动扩充）、补丁回读往返、真实加密游戏解密冒烟（无该游戏时自动跳过）。

用法：uv run python tests/test_pgmmv.py
"""

import json
import os
import shutil
import sys
from pathlib import Path

from _server import FIXTURE_PGMMV, ROOT, TestServer, ensure_fixtures

OUT = FIXTURE_PGMMV.parent / "pgmmv_out"

# 真实 PGMMV 游戏（Twofish 加密）路径只从环境变量读取，不写入仓库；存在时做解密冒烟（只读）
REAL_GAME = (
    Path(os.environ["GT_TEST_PGMMV_GAME"]) if os.environ.get("GT_TEST_PGMMV_GAME") else None
)


def main():
    ensure_fixtures()
    if OUT.exists():
        shutil.rmtree(OUT)

    with TestServer() as c:
        # 1. 目录浏览标记 + 引擎识别
        r = c.get("/api/fs/list", params={"path": str(FIXTURE_PGMMV.parent)}).json()
        hint = next((d["game"] for d in r["dirs"] if d["name"] == FIXTURE_PGMMV.name), None)
        assert hint == "pgmmv", r

        p = c.post(
            "/api/projects", json={"name": "PGMMV测试", "game_dir": str(FIXTURE_PGMMV)}
        ).json()
        pid = p["id"]
        assert p["engine"] == "pgmmv", p
        print(f"[1] 引擎识别 OK: id={pid} engine={p['engine']} title={p['meta'].get('game_title')}")

        # 2. 提取：只提取 locale 文本字典，编辑器标签/空文本不提取
        r = c.post(f"/api/projects/{pid}/extract").json()
        assert r["extracted"] == 4, r
        items = c.get(f"/api/projects/{pid}/entries", params={"size": 100}).json()["items"]
        by_path = {e["json_path"]: e for e in items}
        assert all(e["kind"] == "text" and e["file"] == "project.json" for e in items)
        e1 = by_path["$.textList[0].text.ja_JP"]
        assert e1["source"] == "こんにちは、世界！" and e1["context"]["locale"] == "ja_JP"
        e2 = by_path["$.textList[1].text.ja_JP"]
        assert e2["source"] == "見慣れた教室。\n聞き慣れた声。"
        e3 = by_path["$.sceneList[0].children[0].text.ja_JP"]
        assert e3["context"]["scope"] == "开场 / 对话事件1", e3["context"]
        assert "$.variableList[0].name" not in by_path
        assert "$.textList[2].text.ja_JP" not in by_path
        print(
            f"[2] 提取 OK: {r['extracted']} 条 locale 文本（含 scope 上下文，排除编辑器标签/空文本）"
        )

        # 3. 翻译 + 回填（patch 模式 → 明文 project.json）
        translations = {
            "$.textList[0].text.ja_JP": "你好，世界！",
            "$.textList[1].text.ja_JP": "熟悉的教室。\n耳熟的声音。",
            "$.sceneList[0].children[0].text.ja_JP": "如果我赢了，请把佐纪老师的内裤带来。",
            "$.objectList[0].children[0].text.ja_JP": "黑板上的字",
        }
        for e in items:
            c.patch(f"/api/entries/{e['id']}", json={"translation": translations[e["json_path"]]})
        r = c.post(
            f"/api/projects/{pid}/inject", json={"mode": "patch", "out_dir": str(OUT)}
        ).json()
        assert not r["errors"] and r["entries_applied"] == 4, r
        assert r["files_written"] == ["Resources/data/project.json"], r

        out_proj = OUT / "Resources" / "data" / "project.json"
        raw = out_proj.read_bytes()
        assert not raw.startswith(b"enc"), "输出应为明文（无 enc 头）"
        doc = json.loads(raw.decode("utf-8"))
        assert doc["textList"][0]["text"]["ja_JP"] == "你好，世界！"
        assert doc["textList"][1]["text"]["ja_JP"] == "熟悉的教室。\n耳熟的声音。"
        assert (
            doc["sceneList"][0]["children"][0]["text"]["ja_JP"]
            == "如果我赢了，请把佐纪老师的内裤带来。"
        )
        assert doc["objectList"][0]["children"][0]["text"]["ja_JP"] == "黑板上的字"
        # 非文本字段原样保留
        assert doc["version"] == "1.0.0" and doc["initialLocale"] == "ja_JP"
        assert doc["variableList"][0]["name"] == "变量A"
        print("[3] 回填 OK：明文输出、文本就位、其余字段不变")

        # 4. letterLayout 自动扩充（否则位图字体渲染缺字）
        assert r["layout_chars_added"] > 0, r
        layout = doc["fontList"][0]["letterLayout"]
        for ch in "你好世界熟悉教室耳声音佐纪老师内裤黑板上的字，。":
            assert ch in layout, f"letterLayout 缺字符: {ch}"
        assert layout.startswith("ABCDEFGHIJKLMNOPQRSTUVWXYZ\n"), "原布局应保留在前"
        assert "你" in doc["localeSettings"]["ja_JP"]["letterLayout"]
        print(
            f"[4] letterLayout 扩充 OK: +{r['layout_chars_added']} 字符（fontList + localeSettings）"
        )

        # 5. 补丁回读往返
        p2 = c.post("/api/projects", json={"name": "PGMMV回读", "game_dir": str(OUT)}).json()
        assert p2["engine"] == "pgmmv"
        r2 = c.post(f"/api/projects/{p2['id']}/extract").json()
        assert r2["extracted"] == 4, r2
        items2 = c.get(f"/api/projects/{p2['id']}/entries", params={"size": 100}).json()["items"]
        src2 = {e["json_path"]: e["source"] for e in items2}
        assert src2["$.textList[0].text.ja_JP"] == "你好，世界！"
        print("[5] 补丁回读往返 OK")

    # 6. 真实加密游戏冒烟测试（本机存在该游戏时才跑，全程只读）
    if REAL_GAME is not None and (
        REAL_GAME / "Resources" / "data" / "project.json"
    ).is_file():
        sys.path.insert(0, str(ROOT))
        from backend.engines.pgmmv import crypto
        from backend.engines.pgmmv.adapter import PgmmvAdapter

        assert PgmmvAdapter.detect(REAL_GAME) == "pgmmv"
        key = crypto.load_resource_key(REAL_GAME / "Resources" / "data" / "info.json")
        assert len(key) == 16, key
        data = (REAL_GAME / "Resources" / "data" / "project.json").read_bytes()
        assert crypto.is_encrypted(data)
        dec = crypto.decrypt_resource(data, key)
        assert dec.startswith(b"{")
        real_doc = json.loads(dec.decode("utf-8"))
        assert "textList" in real_doc and "sceneList" in real_doc
        entries, meta = PgmmvAdapter().extract(REAL_GAME)
        assert len(entries) > 100, len(entries)
        assert all(e["kind"] == "text" for e in entries)
        print(f"[6] 真实游戏解密+提取 OK: {len(entries)} 条文本, title={meta.get('game_title')!r}")
    else:
        print("[6] 跳过真实游戏冒烟测试（未配置 GT_TEST_PGMMV_GAME）")

    print("\n=== PGMMV TESTS PASSED ===")


if __name__ == "__main__":
    main()
