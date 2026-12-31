"""导入已有翻译（MTool JSON / CSV / TSV）测试。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import FIXTURE_GAME, TestServer, ensure_fixtures  # noqa: E402

from backend import importer  # noqa: E402


def test_parsers():
    pairs, stats = importer.parse_mtool_json(
        json.dumps(
            {
                "MTool_Meta_DO_NOT_REMOVE x": "meta",
                "こんにちは": "你好",
                "空": "",
                "改行": "第一行\r\n第二行",
            },
            ensure_ascii=False,
        )
    )
    assert stats["skipped"] == 2 and stats["valid"] == 2, stats
    assert pairs["こんにちは"] == "你好"
    assert pairs["改行"] == "第一行\n第二行"

    csv_text = "\ufeffChange,Excluded,Name,Original,jp,zh_TW,en\nNEW,,,你好,你好,您好,\n"
    pairs2, stats2 = importer.parse_game_messages_csv(csv_text)
    assert pairs2 == {"你好": "您好"} and stats2["valid"] == 1

    pairs3, stats3 = importer.parse_tsv("# comment\nこんにちは\t你好\nbadline\n")
    assert pairs3 == {"こんにちは": "你好"} and stats3["skipped"] == 1
    print("[1] MTool/CSV/TSV 解析 + meta 过滤 OK")


def test_api_import():
    ensure_fixtures()
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "game"
        shutil.copytree(FIXTURE_GAME, game)
        (game / "js").mkdir(exist_ok=True)
        (game / "js" / "plugins.js").write_text("var $plugins = [];\n", encoding="utf-8")
        payload = json.dumps(
            {
                "MTool_Meta_DO_NOT_REMOVE": "ignore",
                "こんにちは、\n世界！": "你好，\n世界！",
            },
            ensure_ascii=False,
        ).encode("utf-8")
        with TestServer() as c:
            p = c.post("/api/projects", json={"name": "import-test", "game_dir": str(game)}).json()
            pid = p["id"]
            c.post(f"/api/projects/{pid}/extract")

            pv = c.post(
                f"/api/projects/{pid}/import/preview-upload",
                files={"file": ("翻译文件.json", payload, "application/json")},
            ).json()
            assert pv["summary"]["skipped"] == 1
            assert pv["preview"]["matched_entries"] >= 1, pv

            r = c.post(
                f"/api/projects/{pid}/import/apply-upload",
                files={"file": ("翻译文件.json", payload, "application/json")},
                data={
                    "target": "db",
                    "overwrite": "false",
                    "dry_run": "false",
                    "lang_column": "zh_TW",
                },
            ).json()
            assert r["ok"] and r["db"]["updated"] >= 1, r
            rows = c.get(f"/api/projects/{pid}/entries", params={"q": "こんにちは"}).json()["items"]
            assert any("你好" in (x["translation"] or "") for x in rows), rows

            r2 = c.post(
                f"/api/projects/{pid}/import/apply-upload",
                files={"file": ("翻译文件.json", payload, "application/json")},
                data={
                    "target": "csv",
                    "overwrite": "false",
                    "dry_run": "false",
                    "lang_column": "zh_TW",
                },
            ).json()
            assert r2["ok"] and r2["csv"]["added"] == 1, r2
            csv_path = game / "game_messages.csv"
            assert csv_path.is_file()
            assert "你好，\n世界！" in csv_path.read_text(encoding="utf-8-sig")
        print("[2] 导入 API（预览 / DB / CSV）OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_parsers()
    test_api_import()
    print("\n=== IMPORT TESTS PASSED ===")


if __name__ == "__main__":
    main()
