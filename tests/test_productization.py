"""商业化/产品化能力测试：本地认证、密钥存储、启动向导、回填预览/回滚、QA、任务中心。

用法：uv run python tests/test_productization.py
所有数据均在临时目录/临时服务中，不触碰真实游戏和配置。
"""

import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from _server import FIXTURE_GAME, TestServer, ensure_fixtures  # noqa: E402

from backend import jobs  # noqa: E402


def snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_jobs_exclusive_and_cancel():
    release = threading.Event()
    job = jobs.start_job(
        None,
        "test",
        "测试任务",
        lambda job_id, event, j: event.wait(5),
        exclusive=False,
    )
    assert job["running"]
    assert jobs.cancel_job(job["id"])
    deadline = time.time() + 3
    while time.time() < deadline:
        current = jobs.get_job(job["id"])
        if current and not current["running"]:
            break
        time.sleep(0.05)
    current = jobs.get_job(job["id"])
    assert current and current["status"] == "cancelled", current
    release.set()
    print("[1] 统一任务管理器取消 OK")


def main():
    ensure_fixtures()
    test_jobs_exclusive_and_cancel()
    tmp = Path(tempfile.mkdtemp(prefix="gt-productization-"))
    game = tmp / "game"
    shutil.copytree(FIXTURE_GAME, game)
    try:
        with TestServer() as c:
            # ---- 本地 token 鉴权 ----
            raw = httpx.Client(base_url=str(c.base_url), timeout=20)
            r = raw.get("/api/settings")
            assert r.status_code == 401, r.text
            r = raw.get("/api/settings", headers={"X-GT-Token": "wrong"})
            assert r.status_code == 401
            r = raw.get("/api/health")
            assert r.status_code == 200
            raw.close()
            print("[2] 本地 API token 鉴权 OK")

            # ---- 首次启动 / 工具检测 ----
            boot = c.get("/api/bootstrap/status").json()
            assert boot["first_run"] is True, boot
            assert boot["secret_storage"] in ("file", "keyring")
            assert boot["external_tools"]["cheat_ui_bundled"]["available"] is True
            c.post("/api/bootstrap/complete", json={}).raise_for_status()
            assert c.get("/api/bootstrap/status").json()["first_run"] is False
            tools = c.get("/api/system/tools").json()
            assert "assetstudio" in tools["tools"]
            print("[3] 首次启动状态 / 向导完成 / 外部工具检测 OK")

            # ---- 密钥不落盘 ----
            cfg_path = Path(c.get("/api/settings").json()["config_path"])
            secret_path = cfg_path.with_name("secrets.json")
            c.put(
                "/api/settings",
                json={
                    "settings": {
                        "llm_base_url": "http://127.0.0.1/v1",
                        "llm_model": "mock",
                        "llm_api_key": "sk-test-secret",
                    }
                },
            ).raise_for_status()
            pub = c.get("/api/settings").json()
            assert "llm_api_key" not in pub
            assert pub["llm_api_key_set"] is True and pub["llm_api_key_masked"]
            file_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            assert "llm_api_key" not in file_cfg
            assert secret_path.is_file()
            if os.name != "nt":
                mode = stat.S_IMODE(secret_path.stat().st_mode)
                assert mode & 0o077 == 0, oct(mode)
            c.put(
                "/api/settings",
                json={"settings": {"clear_llm_api_key": True}},
            ).raise_for_status()
            assert c.get("/api/settings").json()["llm_api_key_set"] is False
            print("[4] API Key 密钥存储（不写入 config.json / 权限 0600 / 可清除）OK")

            # ---- 准备项目：复制 fixture 游戏，避免污染共享 fixture ----
            project = c.post(
                "/api/projects", json={"name": "产品化测试", "game_dir": str(game)}
            ).json()
            pid = project["id"]
            c.post(f"/api/projects/{pid}/extract").raise_for_status()
            entries = c.get(f"/api/projects/{pid}/entries", params={"size": 1000}).json()["items"]
            dialogue = [e for e in entries if e["kind"] == "dialogue" and e["source"]][:3]
            assert len(dialogue) >= 3, len(dialogue)
            # 控制符不一致 + 同原文 + 残留假名
            c.patch(
                f"/api/entries/{dialogue[0]['id']}",
                json={"translation": "你好 \\C[9] 世界"},
            ).raise_for_status()
            c.patch(
                f"/api/entries/{dialogue[1]['id']}",
                json={"translation": dialogue[1]["source"]},
            ).raise_for_status()
            c.patch(
                f"/api/entries/{dialogue[2]['id']}",
                json={"translation": "你好こんにちは"},
            ).raise_for_status()

            # ---- QA ----
            qa_all = c.get(f"/api/projects/{pid}/qa", params={"limit": 500}).json()
            cats = qa_all["summary"]["by_category"]
            assert "same_as_source" in cats and "kana_left" in cats, cats
            assert "control_mismatch" in cats, cats
            filtered = c.get(
                f"/api/projects/{pid}/qa", params={"category": "same_as_source"}
            ).json()
            assert filtered["items"] and all(
                i["category"] == "same_as_source" for i in filtered["items"]
            )
            csv_resp = c.get(f"/api/projects/{pid}/qa/export")
            assert csv_resp.text.startswith("\ufeff") and "category" in csv_resp.text
            print("[5] 跨引擎 QA 检查 / 筛选 / CSV 导出 OK")

            # ---- 项目概览 ----
            overview = c.get(f"/api/projects/{pid}/overview").json()
            assert overview["stats"]["total"] > 0
            assert overview["next_action"]["kind"] in {
                "translate",
                "review",
                "qa",
                "inject",
                "configure_llm",
            }
            assert "by_category" in overview["qa_summary"]
            print("[6] 项目进度概览 / 下一步建议 OK")

            # ---- 回填预览 / 验证 / 自动备份 / 回滚 ----
            before = snapshot_tree(game)
            preview = c.post(
                f"/api/projects/{pid}/inject/preview",
                json={"mode": "patch", "out_dir": str(tmp / "patch_out")},
            ).json()
            assert preview["summary"]["files"] >= 1 and preview["errors"] == [], preview
            assert snapshot_tree(game) == before, "预览不应修改游戏文件"
            assert not (tmp / "patch_out").exists(), "预览不应写出目标补丁目录"

            out_dir = tmp / "patch_exec"
            res = c.post(
                f"/api/projects/{pid}/inject",
                json={"mode": "patch", "out_dir": str(out_dir)},
            ).json()
            assert res["verify"]["ok"] is True, res["verify"]
            assert res["operation_id"]
            assert (out_dir / "data").is_dir() or list(out_dir.rglob("*.json"))
            ops = c.get(f"/api/projects/{pid}/inject/operations").json()["operations"]
            assert ops and ops[0]["id"] == res["operation_id"]
            # 补丁模式不能回滚到游戏
            assert (
                c.post(
                    f"/api/projects/{pid}/inject/operations/{res['operation_id']}/rollback"
                ).status_code
                == 400
            )

            # 直接覆盖模式：自动备份 + 回滚恢复原文件
            game_before = snapshot_tree(game)
            res2 = c.post(
                f"/api/projects/{pid}/inject",
                json={"mode": "game"},
            ).json()
            assert res2["verify"]["ok"] is True, res2["verify"]
            assert res2["backup"] and Path(res2["backup"], "manifest.json").is_file()
            assert snapshot_tree(game) != game_before, "覆盖模式应修改游戏文件"
            rb = c.post(
                f"/api/projects/{pid}/inject/operations/{res2['operation_id']}/rollback"
            ).json()
            assert rb["ok"] and rb["restored"], rb
            assert snapshot_tree(game) == game_before, "回滚应逐字节恢复游戏目录"
            ops = c.get(f"/api/projects/{pid}/inject/operations").json()["operations"]
            assert ops[0]["status"] == "rolled_back"
            print("[7] 回填预览 / 执行后验证 / 自动备份 / 一键回滚 OK")

            # ---- 异步提取任务 ----
            p2 = c.post("/api/projects", json={"name": "任务提取", "game_dir": str(game)}).json()
            job = c.post(f"/api/projects/{p2['id']}/extract/start").json()
            assert job["running"] and job["id"]
            deadline = time.time() + 30
            final = None
            while time.time() < deadline:
                final = c.get(f"/api/tasks/{job['id']}").json()
                if not final["running"]:
                    break
                time.sleep(0.2)
            assert final and final["status"] == "succeeded", final
            assert final["result"]["extracted"] > 0
            tasks = c.get("/api/tasks", params={"project_id": p2["id"]}).json()["jobs"]
            assert any(t["id"] == job["id"] for t in tasks)
            print("[8] 异步提取任务 / 统一任务列表 OK")
    finally:
        shutil.rmtree(tmp)
    print("\n=== PRODUCTIZATION TESTS PASSED ===")


if __name__ == "__main__":
    main()
