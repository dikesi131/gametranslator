"""说话人名字扫描/补全测试。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.rpgmaker import hendrix, names  # noqa: E402


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def test_mz_names():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "mz"
        _write_json(game / "data" / "System.json", {"gameTitle": "t"})
        _write_json(
            game / "data" / "Map001.json",
            {
                "events": [
                    None,
                    {
                        "pages": [
                            {
                                "list": [
                                    {
                                        "code": 101,
                                        "indent": 0,
                                        "parameters": ["", 0, 0, 2, "テスト太郎"],
                                    },
                                    {
                                        "code": 401,
                                        "indent": 0,
                                        "parameters": ["\\N<研修生徒X>こんにちは"],
                                    },
                                    {
                                        "code": 101,
                                        "indent": 0,
                                        "parameters": ["", 0, 0, 2, "D-Motion:attack"],
                                    },
                                ]
                            }
                        ]
                    },
                ]
            },
        )
        layout = hendrix.detect_layout(game)
        rows = names.scan_names(layout, settings={})
        by = {r["name"]: r for r in rows}
        assert "テスト太郎" in by and by["テスト太郎"]["count"] == 1
        assert "研修生徒X" in by
        assert not any(k.startswith("D-Motion") for k in by)

        res = names.apply_names(layout, {"テスト太郎": "测试太郎", "研修生徒X": "研修生X"})
        assert res["added"] == 2, res
        rows2 = names.scan_names(layout, settings={})
        by2 = {r["name"]: r for r in rows2}
        assert by2["テスト太郎"]["translation"] == "测试太郎"
        assert by2["テスト太郎"]["source"] == "csv"
        print("[1] MZ 名字扫描 + CSV 合并 OK")
    finally:
        shutil.rmtree(tmp)


def test_mv_names():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "mv"
        _write_json(game / "www" / "data" / "System.json", {"gameTitle": "t"})
        (game / "package.json").write_text("{}", encoding="utf-8")
        _write_json(
            game / "www" / "data" / "CommonEvents.json",
            [
                None,
                {
                    "id": 1,
                    "list": [
                        {"code": 401, "indent": 0, "parameters": ["\\N<なお>こんにちは"]},
                    ],
                },
            ],
        )
        layout = hendrix.detect_layout(game)
        rows = names.scan_names(layout, settings={})
        by = {r["name"]: r for r in rows}
        assert "なお" in by
        assert names.apply_names(layout, {"なお": "奈绪"})["added"] == 1
        print("[2] MV \\N<...> 名字扫描 + 合并 OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_mz_names()
    test_mv_names()
    print("\n=== NAMES TESTS PASSED ===")


if __name__ == "__main__":
    main()
