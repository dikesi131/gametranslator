"""功能测试：目录浏览 API / MTool 格式导出 / 术语表批量导入（含冲突裁决）。

自动拉起隔离后端实例，无需预先启动服务、不触碰正式数据。
用法：uv run python tests/test_new_features.py
"""

import json
import sys
from pathlib import Path

from _server import FIXTURE_GAME, TestServer, ensure_fixtures


def _post(c, url, filename, content, pid, resolutions=None):
    if isinstance(content, str):
        content = content.encode("utf-8")
    mime = "text/csv" if filename.endswith(".csv") else "application/json"
    data = {"project_id": str(pid)}
    if resolutions is not None:
        data["resolutions"] = json.dumps(resolutions, ensure_ascii=False)
    return c.post(url, files={"file": (filename, content, mime)}, data=data).json()


def preview(c, filename, content, pid):
    return _post(c, "/api/glossary/import/preview", filename, content, pid)


def upload(c, filename, content, pid, resolutions=None):
    return _post(c, "/api/glossary/import", filename, content, pid, resolutions)


def terms_of(c, pid):
    g = c.get("/api/glossary", params={"project_id": pid}).json()
    return {x["term"]: x for x in g if x["project_id"] == pid}


def main():
    ensure_fixtures()
    base_parent = str(FIXTURE_GAME.parent)

    with TestServer() as c:
        # 1. 目录浏览 API
        r = c.get("/api/fs/list").json()
        if sys.platform == "win32":
            assert r["path"] == "" and len(r["dirs"]) >= 1, r
        else:
            assert r["path"] == str(Path.home()), r
            assert r["parent"] == str(Path.home().parent), r
            assert len(r["dirs"]) >= 1, r
            assert all(Path(d["path"]).parent == Path.home() for d in r["dirs"]), r
        r = c.get("/api/fs/list", params={"path": base_parent}).json()
        games = [d for d in r["dirs"] if d["name"] == FIXTURE_GAME.name]
        assert games and games[0]["game"] == "rpgmaker-mv/mz", r
        assert r["parent"], r
        assert (
            c.get("/api/fs/list", params={"path": str(FIXTURE_GAME.parent / "不存在")}).status_code
            == 400
        )
        print("[1] 目录浏览 API OK（盘符/子目录/游戏标记/错误处理）")

        # 2. 建项目 + 翻译一条 + MTool 格式导出
        p = c.post("/api/projects", json={"name": "功能验证", "game_dir": str(FIXTURE_GAME)}).json()
        pid = p["id"]
        c.post(f"/api/projects/{pid}/extract")
        e = c.get(
            f"/api/projects/{pid}/entries",
            params={"kind": "dialogue", "file": "CommonEvents.json"},
        ).json()["items"][0]
        c.patch(f"/api/entries/{e['id']}", json={"translation": "你好，\n世界！"})
        pairs = c.get(f"/api/projects/{pid}/export", params={"format": "mtool"}).json()
        assert pairs == {"こんにちは、\n世界！": "你好，\n世界！"}, pairs
        print("[2] MTool 格式导出 OK")

        # 3. 无冲突导入：JSON 字典（MTool 风格）
        g1 = json.dumps({"哈罗德": "Harold", "药水": "Potion"}, ensure_ascii=False)
        pv = preview(c, "g.json", g1, pid)
        assert pv["new"] == 2 and pv["conflicts"] == [], pv
        r = upload(c, "g.json", g1, pid)
        assert r["imported"] == 2 and r["total"] == 2, r
        r = upload(c, "g.json", g1, pid)  # 重复导入 → 未变化
        assert r["imported"] == 0 and r["unchanged"] == 2, r
        print("[3] 批量导入（JSON 字典、重复导入未变化）OK")

        # 4. 同术语不同译文 → 冲突：预检识别 / 未裁决跳过 / resolutions 裁决
        g2 = json.dumps({"药水": "Potion2"}, ensure_ascii=False)
        pv = preview(c, "g2.json", g2, pid)
        assert len(pv["conflicts"]) == 1, pv
        cf = pv["conflicts"][0]
        assert cf["term"] == "药水" and cf["existing"]["translation"] == "Potion", cf
        assert cf["variants"][0]["translation"] == "Potion2", cf

        r = upload(c, "g2.json", g2, pid)  # 不带 resolutions → 跳过，不写库
        assert r["skipped_conflicts"] == 1 and r["updated"] == 0, r
        assert terms_of(c, pid)["药水"]["translation"] == "Potion"

        r = upload(c, "g2.json", g2, pid, resolutions={"药水": "Potion2"})  # 选择导入译文
        assert r["resolved_conflicts"] == 1 and r["updated"] == 1, r
        assert terms_of(c, pid)["药水"]["translation"] == "Potion2"

        g3 = json.dumps({"药水": "Potion3"}, ensure_ascii=False)
        r = upload(c, "g3.json", g3, pid, resolutions={"药水": "Potion2"})  # 选择保留现有
        assert r["updated"] == 0 and r["unchanged"] == 1, r
        assert terms_of(c, pid)["药水"]["translation"] == "Potion2"
        print("[4] 冲突裁决 OK（识别 / 未裁决跳过 / 选新译 / 保留现有）")

        # 5. 文件内部冲突（新术语在文件中给了两个不同译法）
        csv_text = "\ufeffterm,translation,note\n新词,译法A,\n新词,译法B,\n火焰,Fire,\n"
        pv = preview(c, "g.csv", csv_text, pid)
        internal = [x for x in pv["conflicts"] if x["term"] == "新词"]
        assert len(internal) == 1 and internal[0]["existing"] is None, pv
        assert len(internal[0]["variants"]) == 2, internal
        r = upload(c, "g.csv", csv_text, pid)  # 未裁决 → 新词跳过，火焰正常导入
        assert r["imported"] == 1 and r["skipped_conflicts"] == 1, r
        r = upload(c, "g.csv", csv_text, pid, resolutions={"新词": "译法B"})
        assert r["imported"] == 1 and r["resolved_conflicts"] == 1, r
        assert terms_of(c, pid)["新词"]["translation"] == "译法B"
        print("[5] 文件内部同术语多译法冲突裁决 OK")

        # 6. JSON 数组 + 备注更新（译文相同仅备注变化 → 自动更新，不算冲突）
        arr = json.dumps(
            [{"term": "火焰", "translation": "Fire", "note": "属性"}], ensure_ascii=False
        )
        pv = preview(c, "a.json", arr, pid)
        assert pv["conflicts"] == [], pv
        r = upload(c, "a.json", arr, pid)
        assert r["updated"] == 1 and terms_of(c, pid)["火焰"]["note"] == "属性", r
        print("[6] JSON 数组导入 + 备注更新 OK")

        # 7. 不同作用域互不冲突（全局已有译名，项目内可独立导入不同译名）
        r = upload(c, "gl.json", json.dumps({"药水": "全球译名"}, ensure_ascii=False), 0)
        assert r["imported"] == 1, r
        assert terms_of(c, pid)["药水"]["translation"] == "Potion2"  # 项目作用域不受影响
        print("[7] 作用域隔离 OK（全局与项目术语互不干扰）")

    print("\n=== FEATURE TESTS PASSED ===")


if __name__ == "__main__":
    main()
