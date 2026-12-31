"""IL2CPP 静态提取编排测试：Il2CppDumper 命令/缓存 + AssetStudioMod DummyDll 参数。

用法：uv run python tests/test_il2cpp.py
通过 mock subprocess.run 验证编排，不依赖真实 Il2CppDumper / AssetStudioMod。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.unity import adapter as unity_mod  # noqa: E402
from backend.engines.unity.adapter import (  # noqa: E402
    UnityAdapter,
    _il2cpp_dumper_command,
)

DUMP_JSON = {
    "m_Name": "村の名前",
    "m_text": "名前を入力してください",
    "label": "タイトル",
    "iconPath": "Assets/图标/i.png",
    "asciiOnly": "Start Game",
}


def make_il2cpp_game(tmp: Path) -> Path:
    game = tmp / "Game"
    data = game / "Game_Data"
    meta = data / "il2cpp_data" / "Metadata"
    meta.mkdir(parents=True)
    (game / "UnityPlayer.dll").write_bytes(b"x")
    (game / "GameAssembly.dll").write_bytes(b"MZ" + b"\x00" * 100)
    (data / "globalgamemanagers").write_bytes(b"xxxx2022.3.10f1xx")
    (data / "app.info").write_text("co\nテストゲーム\n", encoding="utf-8")
    (meta / "global-metadata.dat").write_bytes(b"\xaf\x1b\xb1\xfa" + b"\x00" * 100)
    return game


class FakeTools:
    def __init__(self, tmp: Path, *, dumper_style="positional", fail_dumper=False):
        self.runtime = Path(sys.executable)
        self.dumper = tmp / "tools" / "Il2CppDumper.dll"
        self.cli = tmp / "tools" / "AssetStudioModCLI"
        self.dumper.parent.mkdir(parents=True, exist_ok=True)
        self.dumper.write_bytes(b"fake")
        self.cli.write_bytes(b"fake")
        self.dumper_style = dumper_style
        self.fail_dumper = fail_dumper
        self.calls = []
        self.dumper_calls = []
        self.asset_calls = []

    def settings(self):
        return {
            "il2cpp_dumper_path": str(self.dumper),
            "il2cpp_dumper_runtime": str(self.runtime),
            "assetstudio_cli_path": str(self.cli),
        }

    def run(self, cmd, **kwargs):
        cmd = [str(x) for x in cmd]
        self.calls.append(cmd)
        if len(cmd) >= 2 and cmd[0] == str(self.runtime) and cmd[1] == str(self.dumper):
            self.dumper_calls.append(cmd)
            if self.fail_dumper:
                return subprocess.CompletedProcess(
                    cmd, 1, stdout="", stderr="Metadata file not found or encrypted."
                )
            if self.dumper_style == "flags":
                if "-i" not in cmd:
                    return subprocess.CompletedProcess(
                        cmd, 0, stdout="Unknown argument: GameAssembly.dll\n", stderr=""
                    )
                out_dir = Path(cmd[cmd.index("-o") + 1])
            else:
                # 经典位置参数: <binary> <metadata> <output>
                if len(cmd) != 5:
                    return subprocess.CompletedProcess(
                        cmd, 0, stdout="Usage: Il2CppDumper.exe <binary> <metadata> <out>\n"
                    )
                out_dir = Path(cmd[-1])
            (out_dir / "DummyDll").mkdir(parents=True, exist_ok=True)
            (out_dir / "DummyDll" / "Assembly-CSharp.dll").write_bytes(b"MZ")
            return subprocess.CompletedProcess(cmd, 0, stdout="Done", stderr="")
        if cmd and cmd[0] == str(self.cli):
            self.asset_calls.append(cmd)
            out_dir = Path(cmd[cmd.index("-o") + 1])
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "GameObject #42.json").write_text(
                json.dumps(DUMP_JSON, ensure_ascii=False), encoding="utf-8"
            )
            return subprocess.CompletedProcess(cmd, 0, stdout="Finished dumping", stderr="")
        raise AssertionError(f"意外子进程调用: {cmd}")


def test_command_builder():
    dll = Path("/x/Il2CppDumper.dll")
    assert _il2cpp_dumper_command(dll, {}) == ["dotnet", str(dll)]
    assert _il2cpp_dumper_command(dll, {"il2cpp_dumper_runtime": "/bin/dotnet"}) == [
        "/bin/dotnet",
        str(dll),
    ]
    tmp = Path(tempfile.mkdtemp())
    try:
        exe = tmp / "Il2CppDumper.exe"
        exe.write_bytes(b"x")
        if os.name != "nt":
            assert _il2cpp_dumper_command(exe, {}) == [str(exe)]
            exe.with_suffix(".dll").write_bytes(b"x")
            assert _il2cpp_dumper_command(exe, {}) == ["dotnet", str(exe.with_suffix(".dll"))]
        else:
            assert _il2cpp_dumper_command(exe, {}) == [str(exe)]
        print("[1] Il2CppDumper 命令构造（dll/dotnet/Windows exe/伴随 dll）OK")
    finally:
        shutil.rmtree(tmp)


def test_positional_and_cache():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_il2cpp_game(tmp)
        tools = FakeTools(tmp)
        dump_root = tmp / "dump"
        a = UnityAdapter()
        assert a.detect(game) == "unity-il2cpp"
        with patch.object(unity_mod.subprocess, "run", side_effect=tools.run):
            entries, meta = a.extract(
                game,
                options={"settings": tools.settings(), "dump_root": str(dump_root)},
            )
            srcs = {e["source"] for e in entries}
            assert "名前を入力してください" in srcs, srcs
            assert "タイトル" in srcs, srcs
            assert "村の名前" not in srcs and "Start Game" not in srcs
            assert not any("iconPath" in e["json_path"] for e in entries)
            assert meta["engine_detail"] == "unity-il2cpp"
            assert meta["game_title"] == "テストゲーム"
            info = meta["il2cpp"]
            assert info["cached"] is False and info["dll_count"] == 1
            assert info["dummy_dir"].endswith("DummyDll")
            assert len(tools.dumper_calls) == 1
            # 第一次尝试：位置参数 <binary> <metadata> <out>
            dcmd = tools.dumper_calls[0]
            assert len(dcmd) == 5
            assert dcmd[-3].endswith("GameAssembly.dll")
            assert dcmd[-2].endswith("global-metadata.dat")
            assert dcmd[-1] == str(Path(info["dummy_dir"]).parent)
            # AssetStudioMod 必须拿到 DummyDll 作为 assembly-folder
            acmd = tools.asset_calls[0]
            idx = acmd.index("--assembly-folder")
            assert acmd[idx + 1] == info["dummy_dir"]
            assert acmd[acmd.index("-m") + 1] == "jsonDump"

            # 第二次：命中缓存，不再调用 Dumper，但仍调用 AssetStudioMod
            entries2, meta2 = a.extract(
                game,
                options={"settings": tools.settings(), "dump_root": str(dump_root)},
            )
            assert len(entries2) == len(entries)
            assert meta2["il2cpp"]["cached"] is True
            assert len(tools.dumper_calls) == 1
            assert len(tools.asset_calls) == 2
        print("[2] IL2CPP 位置参数调用/AssetStudioMod 编排/缓存复用 OK")
    finally:
        shutil.rmtree(tmp)


def test_flags_fallback():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_il2cpp_game(tmp)
        tools = FakeTools(tmp, dumper_style="flags")
        a = UnityAdapter()
        with patch.object(unity_mod.subprocess, "run", side_effect=tools.run):
            entries, meta = a.extract(
                game,
                options={"settings": tools.settings(), "dump_root": str(tmp / "dump")},
            )
            assert any(e["source"] == "名前を入力してください" for e in entries)
            assert len(tools.dumper_calls) == 2
            assert "-i" not in tools.dumper_calls[0]
            second = tools.dumper_calls[1]
            assert "-i" in second and "-m" in second and "-o" in second
            assert meta["il2cpp"]["dummy_dir"].endswith("DummyDll")
        print("[3] Il2CppDumper（AtiDev17 -i/-m/-o 风格）自动回退 OK")
    finally:
        shutil.rmtree(tmp)


def test_readkey_crash_accepted():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_il2cpp_game(tmp)
        tools = FakeTools(tmp)

        def run(cmd, **kwargs):
            cmd = [str(x) for x in cmd]
            if len(cmd) >= 2 and cmd[0] == str(tools.runtime) and cmd[1] == str(tools.dumper):
                out_dir = Path(cmd[-1])
                (out_dir / "DummyDll").mkdir(parents=True, exist_ok=True)
                (out_dir / "DummyDll" / "Assembly-CSharp.dll").write_bytes(b"MZ")
                return subprocess.CompletedProcess(
                    cmd,
                    134,
                    stdout="Generate dummy dll...\nDone!\nPress any key to exit...\n",
                    stderr="Cannot read keys when console input is redirected",
                )
            return tools.run(cmd, **kwargs)

        with patch.object(unity_mod.subprocess, "run", side_effect=run):
            entries, meta = UnityAdapter().extract(
                game,
                options={"settings": tools.settings(), "dump_root": str(tmp / "dump")},
            )
            assert any(e["source"] == "名前を入力してください" for e in entries)
            assert meta["il2cpp"]["cached"] is False
        print("[4] Perfare RequireAnyKey 无控制台非零退出但已生成 DummyDll 仍判成功 OK")
    finally:
        shutil.rmtree(tmp)


def test_errors():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_il2cpp_game(tmp)
        tools = FakeTools(tmp, fail_dumper=True)
        a = UnityAdapter()
        with patch.object(unity_mod.subprocess, "run", side_effect=tools.run):
            try:
                a.extract(
                    game,
                    options={"settings": tools.settings(), "dump_root": str(tmp / "dump")},
                )
                raise AssertionError("Dumper 失败应抛错")
            except RuntimeError as exc:
                assert "未能生成 DummyDll" in str(exc), exc
                assert "encrypted" in str(exc)
        # 缺少 global-metadata.dat
        meta = game / "Game_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat"
        meta.unlink()
        try:
            a.extract(
                game,
                options={"settings": tools.settings(), "dump_root": str(tmp / "dump2")},
            )
            raise AssertionError("缺 metadata 应抛错")
        except RuntimeError as exc:
            assert "IL2CPP" in str(exc) and "global-metadata.dat" in str(exc), exc
        print("[5] Dumper 失败/缺 IL2CPP metadata 错误提示 OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_command_builder()
    test_positional_and_cache()
    test_flags_fallback()
    test_readkey_crash_accepted()
    test_errors()
    print("\n=== IL2CPP TESTS PASSED ===")


if __name__ == "__main__":
    main()
