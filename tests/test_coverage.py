"""game_messages.csv 覆盖率检查测试。"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import FIXTURE_GAME, TestServer, ensure_fixtures  # noqa: E402

from backend.engines.rpgmaker import coverage, hendrix  # noqa: E402


def test_matcher_and_stats():
    ac = coverage.AhoCorasick(["こんにちは", "世界"])
    assert ac.search("こんにちは、世界！")
    assert ac.search("こんにちは世界")
    assert not ac.search("さようなら")

    entries = [
        {
            "id": 1,
            "kind": "dialogue",
            "file": "a.json",
            "json_path": "$.x",
            "source": "こんにちは",
            "translation": "",
        },
        {
            "id": 2,
            "kind": "dialogue",
            "file": "a.json",
            "json_path": "$.y",
            "source": "こんにちは世界",
            "translation": "",
        },
        {
            "id": 3,
            "kind": "name",
            "file": "a.json",
            "json_path": "$.z",
            "source": "未翻訳テスト",
            "translation": "",
        },
        {
            "id": 4,
            "kind": "name",
            "file": "a.json",
            "json_path": "$.w",
            "source": "same",
            "translation": "",
        },
    ]
    rows = [
        {"Original": "こんにちは", "jp": "こんにちは", "zh_TW": "你好"},
        {"Original": "世界", "jp": "世界", "zh_TW": "世界"},  # 译文与原文相同，忽略
    ]
    stats = coverage.compute_coverage(entries, rows, limit=1)
    assert stats["exact"] == 1 and stats["partial"] == 1, stats
    assert stats["uncovered"] == 2 and stats["uncovered_kana"] == 1, stats
    assert len(stats["uncovered_samples"]) == 1
    all_samples = coverage.compute_coverage(entries, rows, limit=None)
    assert len(all_samples["uncovered_samples"]) == 2
    print("[1] Aho-Corasick + 覆盖率统计 OK")


def test_coverage_api():
    ensure_fixtures()
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "game"
        shutil.copytree(FIXTURE_GAME, game)
        layout = hendrix.detect_layout(game)
        hendrix.sync_csv(
            layout,
            [{"source": "こんにちは、\n世界！", "translation": "你好，\n世界！"}],
            dry_run=False,
        )
        with TestServer() as c:
            p = c.post(
                "/api/projects", json={"name": "coverage-test", "game_dir": str(game)}
            ).json()
            pid = p["id"]
            c.post(f"/api/projects/{pid}/extract")
            r = c.get(f"/api/projects/{pid}/runtime/coverage", params={"limit": 5}).json()
            assert r["entries"] > 0 and r["exact"] >= 1 and r["uncovered"] > 0, r
            assert len(r["uncovered_samples"]) <= 5
            export = c.get(f"/api/projects/{pid}/runtime/coverage", params={"format": "csv"})
            assert export.status_code == 200
            assert export.content.startswith(b"\xef\xbb\xbf")
            assert "uncovered" not in export.text  # 不应是 JSON
        print("[2] 覆盖率 API + CSV 导出 OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_matcher_and_stats()
    test_coverage_api()
    print("\n=== COVERAGE TESTS PASSED ===")


if __name__ == "__main__":
    main()
