"""Hendrix 运行时汉化核心测试（不联网、不碰真实游戏）。

用法：uv run python tests/test_hendrix.py
"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.rpgmaker import hendrix  # noqa: E402


def test_layout():
    tmp = Path(tempfile.mkdtemp())
    try:
        mv = tmp / "mv"
        (mv / "www" / "data").mkdir(parents=True)
        (mv / "package.json").write_text("{}", encoding="utf-8")
        assert hendrix.detect_layout(mv).engine == "MV"

        mz = tmp / "mz"
        (mz / "data").mkdir(parents=True)
        assert hendrix.detect_layout(mz).engine == "MZ"

        try:
            hendrix.detect_layout(tmp / "nope")
        except ValueError:
            pass
        else:
            raise AssertionError("非 RPG Maker 目录应报错")
        print("[1] MV/MZ 布局检测 OK")
    finally:
        shutil.rmtree(tmp)


def test_merge():
    header = [*hendrix.HEADER, "Extra"]
    rows = [
        {
            "Change": "OLD",
            "Excluded": "keep",
            "Name": "名前",
            "Original": "こんにちは",
            "jp": "こんにちは",
            "zh_TW": "旧译文",
            "en": "",
            "Extra": "x",
        },
        {
            "Change": "OLD",
            "Excluded": "",
            "Name": "",
            "Original": "さようなら",
            "jp": "さようなら",
            "zh_TW": "再见",
            "en": "",
            "Extra": "y",
        },
    ]
    pairs = {"こんにちは": "你好", "新しい": "新的"}
    new_header, merged, stats = hendrix.merge_rows(header, rows, pairs, "zh_TW")
    assert new_header == header
    by_key = {r["Original"]: r for r in merged}
    assert by_key["こんにちは"]["zh_TW"] == "你好"
    assert by_key["こんにちは"]["Excluded"] == "keep"  # 额外列保留
    assert by_key["さようなら"]["zh_TW"] == "再见"
    assert by_key["新しい"]["Change"] == "NEW"
    assert stats == {"existing": 2, "updated": 1, "added": 1, "unchanged": 0}, stats
    print("[2] CSV 合并（DB 优先 / 保留额外列 / 新增）OK")


def test_write_and_backup():
    tmp = Path(tempfile.mkdtemp())
    try:
        path = tmp / "game_messages.csv"
        header, rows, _ = hendrix.merge_rows(
            hendrix.HEADER, [], {"セーブしますか？": "要保存吗？"}, "zh_TW"
        )
        hendrix.write_csv(path, header, rows)
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")
        header2, rows2 = hendrix.read_csv(path)
        assert header2[:7] == hendrix.HEADER
        assert rows2[0]["zh_TW"] == "要保存吗？"

        header3, rows3, _ = hendrix.merge_rows(
            header2, rows2, {"セーブしますか？": "是否保存？"}, "zh_TW"
        )
        backup = hendrix.write_csv(path, header3, rows3)
        assert backup and backup.is_file()
        _, old = hendrix.read_csv(backup)
        assert old[0]["zh_TW"] == "要保存吗？"
        _, new = hendrix.read_csv(path)
        assert new[0]["zh_TW"] == "是否保存？"
        print("[3] BOM 写入 + 首次备份 OK")
    finally:
        shutil.rmtree(tmp)


def test_export_escaping():
    rows = [{"source": 'a,b"c\n次行', "translation": '甲,乙"丙\n丁'}]
    text, stats = hendrix.build_export(rows)
    assert text.startswith("\ufeff")
    assert "Change,Excluded,Name,Original,jp,zh_TW,en" in text
    assert '"a,b""c' in text and '"甲,乙""丙' in text
    assert stats["added"] == 1
    print("[4] CSV 导出转义 OK")


def test_sync_csv():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "game"
        (game / "data").mkdir(parents=True)
        layout = hendrix.detect_layout(game)
        rows = [{"source": "こんにちは", "translation": "你好"}]

        dry = hendrix.sync_csv(layout, rows, dry_run=True)
        assert dry["added"] == 1 and not layout.csv_path.exists()

        written = hendrix.sync_csv(layout, rows)
        assert written["added"] == 1 and layout.csv_path.is_file()
        _, csv_rows = hendrix.read_csv(layout.csv_path)
        assert csv_rows[0]["Original"] == "こんにちは"

        again = hendrix.sync_csv(layout, [{"source": "こんにちは", "translation": "您好"}])
        assert again["updated"] == 1
        _, csv_rows = hendrix.read_csv(layout.csv_path)
        assert csv_rows[0]["zh_TW"] == "您好"

        empty = tmp / "empty"
        (empty / "data").mkdir(parents=True)
        try:
            hendrix.sync_csv(hendrix.detect_layout(empty), [])
        except ValueError:
            pass
        else:
            raise AssertionError("无译文且无现有 CSV 时应拒绝写入")
        print("[5] sync-csv 预览/写入/更新/空数据保护 OK")
    finally:
        shutil.rmtree(tmp)


def test_install_args():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "game"
        (game / "data").mkdir(parents=True)
        layout = hendrix.detect_layout(game)
        plugin = tmp / "Hendrix_Localization.js"
        plugin.write_text("// fake", encoding="utf-8")
        args = hendrix.build_install_args(
            layout,
            plugin,
            {},
            {
                "lang_column": "zh_TW",
                "default_language": "zh_TW",
                "partial_matching": True,
                "use_cache": False,
                "install_name_window": False,
                "force": True,
                "dry_run": True,
            },
        )
        assert args[0] == "install-hendrix"
        assert "--no-name-window" in args
        assert "--no-use-cache" in args
        assert "--force" in args and "--dry-run" in args
        assert args[args.index("--hendrix") + 1] == str(plugin)
        print("[6] 安装器参数构造 OK")
    finally:
        shutil.rmtree(tmp)


def test_run_installer():
    tmp = Path(tempfile.mkdtemp())
    try:
        fake = tmp / "fake_installer.py"
        fake.write_text("import sys\nprint('ARGS:' + ' '.join(sys.argv[1:]))\n", encoding="utf-8")
        result = hendrix.run_installer(fake, ["check", "--game", "/tmp/x"], timeout=30)
        assert result["ok"] and "ARGS:check" in result["log"], result
        print("[7] 安装器子进程调用 OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_layout()
    test_merge()
    test_write_and_backup()
    test_export_escaping()
    test_sync_csv()
    test_install_args()
    test_run_installer()
    print("\n=== HENDRIX TESTS PASSED ===")


if __name__ == "__main__":
    main()
