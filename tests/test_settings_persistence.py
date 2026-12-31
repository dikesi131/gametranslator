"""设置持久化（config.json 双写与恢复）与批量机翻跳过分类测试。

自动拉起隔离后端实例（临时 DB + 临时 config.json），不触碰正式设置与数据。
用法：uv run python tests/test_settings_persistence.py
"""

import json
import sys
import tempfile
import threading
from pathlib import Path

from _server import FIXTURE_GAME, ROOT, TestServer, ensure_fixtures, start_mock_llm, wait_job

GAME = FIXTURE_GAME


def main():
    ensure_fixtures()
    _mock, mock_url = start_mock_llm()

    with TestServer() as c:
        config_path = Path(c.get("/api/settings").json()["config_path"])
        assert config_path.name == "config.json", config_path

        # 1. 保存设置 → 同步写入 config.json（隔离实例的临时路径）
        new_cfg = {
            "llm_base_url": mock_url,
            "llm_api_key": "mock-key",
            "llm_model": "mock-model",
            "skip_kinds": "script,plugin_command,comment,note",
            "il2cpp_dumper_path": "/opt/Il2CppDumper/Il2CppDumper.dll",
            "il2cpp_dumper_runtime": "/usr/bin/dotnet",
            "cheat_package_path": "/opt/rpg-cheat-ui-1.14.1",
        }
        c.put("/api/settings", json={"settings": new_cfg}).raise_for_status()
        assert config_path.is_file(), "config.json 未生成"
        file_cfg = json.loads(config_path.read_text(encoding="utf-8"))
        for k, v in new_cfg.items():
            if k == "llm_api_key":
                continue
            assert file_cfg[k] == v, (k, file_cfg.get(k))
        assert "llm_api_key" not in file_cfg, "API Key 不应写入 config.json"
        print(f"[1] 设置保存同步写入 config.json（API Key 不落盘）OK: {config_path}")

        # 2. 模拟数据库丢失：全新 DB 启动时从 config.json 恢复
        sys.path.insert(0, str(ROOT))
        from backend import db as dbmod

        dbmod.DB_PATH = Path(tempfile.mkdtemp()) / "fresh.db"
        dbmod.CONFIG_PATH = config_path
        dbmod._local = threading.local()
        dbmod.init_db()
        assert dbmod.get_settings()["llm_model"] == "", "全新 DB 应为空设置"
        n = dbmod.seed_settings_from_file()
        cfg2 = dbmod.get_settings()
        assert n >= 4, n
        assert cfg2["llm_model"] == "mock-model", cfg2
        assert cfg2["llm_api_key"] == "mock-key", cfg2
        assert cfg2["skip_kinds"] == "script,plugin_command,comment,note", cfg2
        assert cfg2["il2cpp_dumper_path"] == "/opt/Il2CppDumper/Il2CppDumper.dll", cfg2
        assert cfg2["il2cpp_dumper_runtime"] == "/usr/bin/dotnet", cfg2
        assert cfg2["cheat_package_path"] == "/opt/rpg-cheat-ui-1.14.1", cfg2
        print(f"[2] 数据库重置后从 config.json 自动恢复 {n} 项设置 OK")

        # 3. 批量机翻默认跳过分类（fixture: script1 + plugin_command2 + comment1 + note2 = 6）
        pid = c.post("/api/projects", json={"name": "跳过验证", "game_dir": str(GAME)}).json()["id"]
        c.post(f"/api/projects/{pid}/extract")
        job = c.post(f"/api/projects/{pid}/translate", json={"only_untranslated": True}).json()
        assert job["total"] == 65 and job["skipped"] == 6, job
        job = wait_job(c, pid)
        assert job["done"] == 65 and job["failed"] == 0, job
        for kind, expect in (("script", 1), ("plugin_command", 2), ("comment", 1), ("note", 2)):
            r = c.get(
                f"/api/projects/{pid}/entries", params={"kind": kind, "translated": "no"}
            ).json()
            assert r["total"] == expect, (kind, r["total"])
        print("[3] 批量机翻默认跳过 6 条非翻译分类 OK")

        # 4. 显式勾选 ids 不受跳过限制
        pc = c.get(
            f"/api/projects/{pid}/entries",
            params={"kind": "plugin_command", "translated": "no"},
        ).json()
        job2 = c.post(
            f"/api/projects/{pid}/translate", json={"ids": [e["id"] for e in pc["items"]]}
        ).json()
        assert job2["total"] == 2 and job2.get("skipped", 0) == 0, job2
        job2 = wait_job(c, pid)
        assert job2["done"] == 2 and job2["failed"] == 0, job2
        print("[4] 显式勾选条目仍可机翻跳过分类 OK")

        # 5. 自定义跳过列表（只跳 script）
        c.put("/api/settings", json={"settings": {"skip_kinds": "script"}})
        pid2 = c.post("/api/projects", json={"name": "跳过验证2", "game_dir": str(GAME)}).json()[
            "id"
        ]
        c.post(f"/api/projects/{pid2}/extract")
        job3 = c.post(f"/api/projects/{pid2}/translate", json={"only_untranslated": True}).json()
        assert job3["total"] == 70 and job3["skipped"] == 1, job3
        job3 = wait_job(c, pid2)
        assert job3["done"] == 70 and job3["failed"] == 0, job3
        print("[5] 自定义跳过分类 OK（只跳 script：total=70，skipped=1）")

    print("\n=== SETTINGS/SKIP TESTS PASSED ===")


if __name__ == "__main__":
    main()
