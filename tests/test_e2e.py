"""端到端测试（自动拉起隔离后端实例，无需预先启动服务、不触碰正式数据）。

用法：uv run python tests/test_e2e.py

覆盖：设置连通 → 建项目/引擎识别 → 提取 → 筛选 → 人工翻译 → 术语表
→ 批量机翻（默认跳过分类 + 术语注入）→ 统计/CSV/MTool 导出 → 回填
（指令链扩展、索引位移、跳过分类保持原文、紧凑格式）→ 补丁回读 → 翻译记忆零调用命中。
"""

import json
import shutil

from _server import FIXTURE_GAME, TestServer, ensure_fixtures, start_mock_llm, wait_job

OUT = FIXTURE_GAME.parent / "inject_out"


def main():
    ensure_fixtures()
    if OUT.exists():
        shutil.rmtree(OUT)
    mock, mock_url = start_mock_llm()

    with TestServer() as c:
        # 1. 设置指向模拟 LLM + 连通性测试
        c.put(
            "/api/settings",
            json={
                "settings": {
                    "llm_base_url": mock_url,
                    "llm_api_key": "mock",
                    "llm_model": "mock-model",
                    "batch_size": "5",
                    "concurrency": "2",
                }
            },
        ).raise_for_status()
        t = c.post("/api/settings/test").json()
        assert t["ok"] and t["sample"] == "【机翻】こんにちは、世界！", t
        print("[1] 设置与连通性测试 OK")

        # 2. 建项目（自动识别引擎）
        p = c.post("/api/projects", json={"name": "测试游戏", "game_dir": str(FIXTURE_GAME)}).json()
        pid = p["id"]
        assert p["engine"] in ("rpgmaker-mv", "rpgmaker-mz"), p
        print(f"[2] 创建项目 OK: id={pid} engine={p['engine']}")

        # 3. 提取
        r = c.post(f"/api/projects/{pid}/extract").json()
        assert r["extracted"] == 71 and r["new"] == 71, r
        print(f"[3] 提取 OK: {r['extracted']} 条, meta={r['meta']}")

        # 4. 浏览与筛选
        assert (
            c.get(f"/api/projects/{pid}/entries", params={"kind": "dialogue"}).json()["total"] == 3
        )
        assert c.get(f"/api/projects/{pid}/entries", params={"q": "はい"}).json()["total"] == 2
        print("[4] 条目筛选 OK")

        # 5. 人工翻译（2行原文 → 3行译文，验证回填指令链扩展）
        ce = next(
            e
            for e in c.get(
                f"/api/projects/{pid}/entries",
                params={"kind": "dialogue", "file": "CommonEvents.json"},
            ).json()["items"]
        )
        r = c.patch(
            f"/api/entries/{ce['id']}", json={"translation": "第一行\n第二行\n第三行"}
        ).json()
        assert r["status"] == "done", r
        print("[5] 人工翻译保存 OK（状态自动→done）")

        # 6. 术语表
        c.post(
            "/api/glossary", json={"project_id": 0, "term": "ハロルド", "translation": "哈罗德"}
        ).raise_for_status()
        print("[6] 术语表 OK")

        # 7. 批量机翻：默认跳过 6 条非翻译分类（script1 + plugin_command2 + comment1 + note2）
        job = c.post(f"/api/projects/{pid}/translate", json={"only_untranslated": True}).json()
        assert job["total"] == 64 and job["skipped"] == 6, job
        job = wait_job(c, pid)
        assert job["done"] == 64 and job["failed"] == 0 and job["tm_hits"] == 0, job
        assert mock.glossary_seen, "术语表未注入提示词"
        print(f"[7] 批量机翻 OK: done={job['done']} skipped={job['skipped']} failed=0")

        # 8. 统计与导出
        s = c.get(f"/api/projects/{pid}/stats").json()
        assert (
            s["translated"] == 65 and s["by_status"]["mt"] == 64 and s["by_status"]["done"] == 1
        ), s
        csv_resp = c.get(f"/api/projects/{pid}/export", params={"format": "csv"})
        assert csv_resp.status_code == 200 and csv_resp.text.startswith("\ufeff")
        mtool = c.get(f"/api/projects/{pid}/export", params={"format": "mtool"}).json()
        assert mtool["こんにちは、\n世界！"] == "第一行\n第二行\n第三行"
        # 65 条已翻译，其中 6 组原文重复（攻击/防御/最大HP/最大MP/勇者/はい）去重后 59 键
        assert len(mtool) == 59, len(mtool)
        print("[8] 统计 / CSV / MTool 导出 OK")

        # 9. 回填为补丁目录
        r = c.post(
            f"/api/projects/{pid}/inject", json={"mode": "patch", "out_dir": str(OUT)}
        ).json()
        assert not r["errors"] and r["entries_applied"] == 65, r
        assert len(r["files_written"]) == 14, r["files_written"]
        print(f"[9] 回填 OK: {len(r['files_written'])} 文件 / {r['entries_applied']} 条")

        # 10. 回填内容逐项验证
        lst = json.loads((OUT / "data" / "CommonEvents.json").read_text(encoding="utf-8"))[1][
            "list"
        ]
        assert lst[0]["code"] == 101
        assert [lst[i]["parameters"][0] for i in (1, 2, 3)] == ["第一行", "第二行", "第三行"]
        assert [lst[i]["code"] for i in (1, 2, 3)] == [401, 401, 401]
        assert lst[4]["code"] == 102 and lst[4]["parameters"][0] == [
            "【机翻】はい",
            "【机翻】いいえ",
        ]
        assert lst[5]["code"] == 402 and lst[5]["parameters"][1] == "【机翻】はい"
        # comment / script / plugin_command 属跳过分类 → 保持原文
        i108 = next(i for i, x in enumerate(lst) if x["code"] == 108)
        assert lst[i108]["parameters"][0] == "dev note"
        assert lst[i108 + 1]["parameters"][0] == "second line"
        i355 = next(i for i, x in enumerate(lst) if x["code"] == 355)
        assert lst[i355]["parameters"][0] == "$gameMessage.add('hi')"
        i320 = next(i for i, x in enumerate(lst) if x["code"] == 320)
        assert lst[i320]["parameters"][1] == "【机翻】新哈罗德"

        sys_doc = json.loads((OUT / "data" / "System.json").read_text(encoding="utf-8"))
        assert sys_doc["gameTitle"] == "【机翻】テストクエスト"
        assert sys_doc["terms"]["basic"][0] == "【机翻】等级"
        assert sys_doc["currencyUnit"] == "【机翻】G"

        m1_raw = (OUT / "data" / "Map001.json").read_text(encoding="utf-8")
        ml = json.loads(m1_raw)["events"][1]["pages"][0]["list"]
        assert ml[1]["parameters"][0] == "【机翻】欢迎来到村子。"
        assert ml[2]["parameters"][0] == "YEP_MessageCore width 50"  # 跳过分类保持原文
        assert ml[3]["parameters"][3]["text"] == "MZ插件文本"  # 同上
        assert ml[4]["code"] == 324 and ml[4]["parameters"][1] == "【机翻】小勇者"
        assert '", "' not in m1_raw and '": ' not in m1_raw, "输出应为无空格紧凑 JSON"
        print("[10] 回填内容逐项验证 OK（链扩展/位移/跳过保持/紧凑格式）")

        # 11. 补丁回读：结构完好可再次提取
        p2 = c.post("/api/projects", json={"name": "回读验证", "game_dir": str(OUT)}).json()
        r2 = c.post(f"/api/projects/{p2['id']}/extract").json()
        assert r2["extracted"] == 71, r2
        ce2 = next(
            e
            for e in c.get(
                f"/api/projects/{p2['id']}/entries",
                params={"kind": "dialogue", "file": "CommonEvents.json"},
            ).json()["items"]
        )
        assert ce2["source"] == "第一行\n第二行\n第三行", ce2
        print("[11] 补丁回读验证 OK")

        # 12. 翻译记忆：全部命中且零 LLM 调用
        calls_before = mock.calls
        p3 = c.post("/api/projects", json={"name": "TM验证", "game_dir": str(FIXTURE_GAME)}).json()
        c.post(f"/api/projects/{p3['id']}/extract")
        job = c.post(f"/api/projects/{p3['id']}/translate", json={"only_untranslated": True}).json()
        assert job["total"] == 65, job
        job = wait_job(c, p3["id"])
        assert job["tm_hits"] == 65 and job["done"] == 65 and job["failed"] == 0, job
        assert mock.calls == calls_before, "TM 全命中阶段不应调用 LLM"
        print(f"[12] 翻译记忆 OK: {job['tm_hits']}/65 全部命中（0 次 LLM 调用）")

    print("\n=== E2E ALL PASSED ===")


if __name__ == "__main__":
    main()
