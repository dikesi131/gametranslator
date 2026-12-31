"""工作台增强测试：上下文/建议、查找替换、翻译估算/失败重试、QA 规则缓存、异步回填任务。

用法：uv run python tests/test_workbench_features.py
"""

import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from _server import FIXTURE_GAME, TestServer, ensure_fixtures  # noqa: E402


def wait_task(c, job_id, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = c.get(f"/api/tasks/{job_id}").json()
        if not job.get("running"):
            return job
        time.sleep(0.2)
    raise AssertionError("task timeout")


def main():
    ensure_fixtures()
    tmp = Path(tempfile.mkdtemp(prefix="gt-workbench-features-"))
    game = tmp / "game"
    shutil.copytree(FIXTURE_GAME, game)
    try:
        with TestServer() as c:
            p = c.post("/api/projects", json={"name": "工作台测试", "game_dir": str(game)}).json()
            pid = p["id"]
            c.post(f"/api/projects/{pid}/extract").raise_for_status()
            items = c.get(f"/api/projects/{pid}/entries", params={"size": 1000}).json()["items"]
            dialogue = [e for e in items if e["kind"] == "dialogue" and e["source"]]
            assert len(dialogue) >= 2
            target = dialogue[0]
            other = dialogue[1]
            term = target["source"][:2]
            c.post(
                "/api/glossary",
                json={"project_id": pid, "term": term, "translation": "术语译名"},
            ).raise_for_status()

            # 上下文与建议
            ctx = c.get(f"/api/projects/{pid}/entries/{target['id']}/context").json()
            assert ctx["entry"]["id"] == target["id"]
            assert "before" in ctx and "after" in ctx
            c.patch(
                f"/api/entries/{target['id']}",
                json={"translation": "你好世界", "status": "done"},
            ).raise_for_status()
            sug = c.get(f"/api/projects/{pid}/entries/{target['id']}/suggestions").json()
            assert any(
                g["term"] == term and g["translation"] == "术语译名" for g in sug["glossary"]
            ), sug
            assert sug["tm_exact"] == "你好世界", sug
            print("[1] 条目上下文与术语/TM 建议 OK")

            # 查找替换：预览不落库、数量变化 409、成功替换
            preview = c.post(
                f"/api/projects/{pid}/replace/preview",
                json={"query": "你好", "replacement": "您好", "field": "translation"},
            ).json()
            assert preview["count"] >= 1 and preview["samples"], preview
            current = c.get(f"/api/projects/{pid}/entries/{target['id']}/context").json()["entry"]
            assert current["translation"] == "你好世界"
            bad_expected = c.post(
                f"/api/projects/{pid}/replace",
                json={
                    "query": "你好",
                    "replacement": "您好",
                    "field": "translation",
                    "expected_count": preview["count"] + 5,
                },
            )
            assert bad_expected.status_code == 409, bad_expected.text
            applied = c.post(
                f"/api/projects/{pid}/replace",
                json={
                    "query": "你好",
                    "replacement": "您好",
                    "field": "translation",
                    "expected_count": preview["count"],
                },
            ).json()
            assert applied["updated"] == preview["count"], applied
            assert (
                c.get(f"/api/projects/{pid}/entries/{target['id']}/context").json()["entry"][
                    "translation"
                ]
                == "您好世界"
            )
            # 正则非法/非法 field
            assert (
                c.post(
                    f"/api/projects/{pid}/replace/preview",
                    json={"query": "(", "use_regex": True},
                ).status_code
                == 400
            )
            assert (
                c.post(
                    f"/api/projects/{pid}/replace/preview",
                    json={"query": "x", "field": "bad"},
                ).status_code
                == 400
            )
            print("[2] 查找替换预览/数量校验/应用/非法输入 OK")

            # 翻译估算
            est = c.post(f"/api/projects/{pid}/translate/estimate", json={}).json()
            assert est["entries"] > 0 and est["chars"] > 0 and est["batches"] >= 1, est
            print("[3] 翻译估算 OK")

            # QA 规则禁用 + 摘要缓存
            c.patch(
                f"/api/entries/{other['id']}",
                json={"translation": "残留こんにちは", "status": "done"},
            ).raise_for_status()
            qa1 = c.get(f"/api/projects/{pid}/qa").json()
            assert "kana_left" in qa1["summary"]["by_category"], qa1["summary"]
            c.put(
                "/api/settings", json={"settings": {"qa_disabled_rules": "kana_left"}}
            ).raise_for_status()
            qa2 = c.get(f"/api/projects/{pid}/qa").json()
            assert "kana_left" not in qa2["summary"]["by_category"], qa2["summary"]
            ov1 = c.get(f"/api/projects/{pid}/overview").json()
            ov2 = c.get(f"/api/projects/{pid}/overview").json()
            assert ov1["qa_summary"] == ov2["qa_summary"]
            c.put("/api/settings", json={"settings": {"qa_disabled_rules": ""}}).raise_for_status()
            print("[4] QA 规则禁用 / 概览摘要缓存 OK")

            # 翻译失败重试：provider 指向不可用端口，关闭免费降级
            c.put(
                "/api/settings",
                json={
                    "settings": {
                        "fallback_enabled": "0",
                        "llm_base_url": "",
                        "llm_model": "",
                    }
                },
            ).raise_for_status()
            job = c.post(
                f"/api/projects/{pid}/translate",
                json={
                    "ids": [target["id"]],
                    "provider": {
                        "llm_base_url": "http://127.0.0.1:9/v1",
                        "llm_model": "bad",
                        "batch_size": "1",
                        "concurrency": "1",
                    },
                },
            ).json()
            done = wait_task(c, job["id"])
            assert done["status"] == "succeeded", done
            assert done["failed"] == 1 and target["id"] in done.get("failed_entry_ids", []), done
            retry = c.post(
                f"/api/projects/{pid}/translate",
                json={
                    "retry_failed": True,
                    "provider": {
                        "llm_base_url": "http://127.0.0.1:9/v1",
                        "llm_model": "bad",
                        "batch_size": "1",
                        "concurrency": "1",
                    },
                },
            )
            assert retry.status_code == 200, retry.text
            retry_job = retry.json()
            assert retry_job["total"] == 1
            wait_task(c, retry_job["id"])
            print("[5] 翻译失败条目记录与重试 OK")

            # 异步回填预览/执行（复用 preview_id）
            # 先恢复 target 的译文为可回填内容，并设置一个正常条目
            c.put(
                "/api/settings",
                json={"settings": {"fallback_enabled": "1"}},
            ).raise_for_status()
            preview_job = c.post(
                f"/api/projects/{pid}/inject/preview",
                json={"mode": "patch", "out_dir": str(tmp / "patch_async"), "background": True},
            ).json()
            assert preview_job["running"] and preview_job["cancellable"] is True
            done_preview = wait_task(c, preview_job["id"])
            assert done_preview["status"] == "succeeded", done_preview
            prev = done_preview["result"]
            assert prev["preview_id"] and prev["qa_summary"] is not None
            exec_job = c.post(
                f"/api/projects/{pid}/inject",
                json={
                    "mode": "patch",
                    "out_dir": str(tmp / "patch_async"),
                    "preview_id": prev["preview_id"],
                    "background": True,
                },
            ).json()
            assert exec_job["cancellable"] is False
            done_exec = wait_task(c, exec_job["id"])
            assert done_exec["status"] == "succeeded", done_exec
            assert done_exec["result"]["verify"]["ok"] is True
            assert (tmp / "patch_async").exists()
            print("[6] 异步回填预览/执行任务与 preview_id 复用 OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n=== WORKBENCH FEATURES TESTS PASSED ===")


if __name__ == "__main__":
    main()
