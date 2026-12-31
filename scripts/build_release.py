#!/usr/bin/env python3
"""构建发布包：源码发布 zip（必选）+ Windows/Linux 便携包（PyInstaller 可用时）。

用法：
    uv run python scripts/build_release.py
    uv run python scripts/build_release.py --skip-frontend
    uv run python scripts/build_release.py --source-only
所有产物写入 translator/build/release/，绝不包含 config.json、data/ 或 API Key。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

# 英文 Windows 的控制台默认是 cp1252，下面的中文 print 会 UnicodeEncodeError 让构建崩掉
for _stream in (sys.stdout, sys.stderr):
    if isinstance(_stream, io.TextIOWrapper):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "release"
VERSION = (ROOT / "backend" / "__init__.py").read_text(encoding="utf-8").split('"')[1]


def run(cmd, cwd=None):
    print("+", " ".join(str(x) for x in cmd))
    subprocess.run([str(x) for x in cmd], cwd=str(cwd or ROOT), check=True)


def ensure_frontend(skip: bool):
    dist = ROOT / "frontend" / "dist"
    if skip and dist.is_dir():
        return
    if not (ROOT / "frontend" / "node_modules").is_dir():
        run(["npm", "install"], cwd=ROOT / "frontend")
    run(["npm", "run", "build"], cwd=ROOT / "frontend")
    assert (dist / "index.html").is_file(), "frontend build 失败"


def ignore_build_junk(directory: str, names: list[str]):
    ignored = set()
    for n in names:
        if n in {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv"}:
            ignored.add(n)
        if n.endswith((".pyc", ".pyo")):
            ignored.add(n)
    return ignored


def zip_dir(src: Path, zip_path: Path, arc_root: str):
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(src.rglob("*")):
            if not fp.is_file():
                continue
            if fp.name in {"config.json", "config.json.tmp", "secrets.json"}:
                continue
            rel = fp.relative_to(src).as_posix()
            zf.write(fp, f"{arc_root}/{rel}")


def build_source_release() -> Path:
    stage = BUILD / f"GameTranslator-{VERSION}-source"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    for name in (
        "run.py",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "LICENSE",
        "THIRD_PARTY_NOTICES.md",
        "CHANGELOG.md",
    ):
        shutil.copy2(ROOT / name, stage / name)
    for name in ("README.md", "README_zh.md"):
        shutil.copy2(ROOT / name, stage / name)
    shutil.copytree(ROOT / "backend", stage / "backend", ignore=ignore_build_junk)
    shutil.copytree(ROOT / "vendor", stage / "vendor")
    shutil.copytree(ROOT / "scripts", stage / "scripts", ignore=ignore_build_junk)
    shutil.copytree(ROOT / "frontend" / "dist", stage / "frontend" / "dist")
    shutil.copytree(ROOT / "packaging", stage / "packaging", ignore=ignore_build_junk)
    (stage / "START_HERE.txt").write_text(
        "Game Translator 源码发布包\n\n"
        "1. 安装 uv（https://docs.astral.sh/uv/）\n"
        "2. 在本目录执行: uv sync && uv run python run.py\n"
        "3. 浏览器会自动打开；首次启动按向导配置模型 API Key。\n\n"
        "本包不包含 config.json / data / API Key；请填写自己的模型配置。\n"
        "依赖的第三方工具（AssetStudioMod / Il2CppDumper / Hendrix 插件）需自行提供，"
        "不随包分发。\n",
        encoding="utf-8",
    )
    zip_path = BUILD / f"GameTranslator-{VERSION}-source.zip"
    zip_dir(stage, zip_path, f"GameTranslator-{VERSION}-source")
    print("源码包:", zip_path)
    return zip_path


def build_bundle() -> Path | None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("未安装 PyInstaller，跳过便携包构建（pip install pyinstaller 后重试）")
        return None
    dist_root = BUILD / "pyinstaller-dist"
    work_root = BUILD / "pyinstaller-work"
    if dist_root.exists():
        shutil.rmtree(dist_root)
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            str(ROOT / "packaging" / "translator.spec"),
            "--noconfirm",
            "--clean",
            "--distpath",
            str(dist_root),
            "--workpath",
            str(work_root),
        ]
    )
    app_dir = dist_root / "GameTranslator"
    if not app_dir.is_dir():
        raise SystemExit("PyInstaller 未生成 GameTranslator 目录")
    for extra in (
        ROOT / "LICENSE",
        ROOT / "README_zh.md",
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
    ):
        if extra.is_file():
            shutil.copy2(extra, app_dir / extra.name)
    verify_bundle(app_dir)
    # 便携模式标记：数据放在程序同级 data/ 目录，升级覆盖不会丢用户数据
    (app_dir / "portable.flag").write_text(
        "portable mode: data stored next to executable\n", encoding="utf-8"
    )
    (app_dir / "启动说明.txt").write_text(
        "Game Translator 便携版\n\n"
        "1. 解压整个目录，双击 GameTranslator.exe（或启动.bat）\n"
        "2. 浏览器自动打开；首次启动按向导配置模型 API Key\n"
        "3. 数据保存在本目录 data/；删除 data/ 可重置项目（设置会从 config.json 恢复）\n"
        "4. config.json / secrets.json 含个人 API Key，请勿分享给他人\n\n"
        "依赖的外部工具（AssetStudioMod / Il2CppDumper / Hendrix 插件）不随包分发，需自行配置。\n",
        encoding="utf-8",
    )
    if sys.platform == "win32":
        (app_dir / "启动.bat").write_text(
            '@echo off\r\ncd /d %~dp0\r\nstart "" "%~dp0GameTranslator.exe"\r\n',
            encoding="utf-8",
        )
    plat = (
        "win64" if sys.platform == "win32" else ("macos" if sys.platform == "darwin" else "linux64")
    )
    zip_path = BUILD / f"GameTranslator-{VERSION}-{plat}.zip"
    zip_dir(app_dir, zip_path, f"GameTranslator-{VERSION}")
    print("便携包:", zip_path)
    return zip_path


def verify_bundle(app_dir: Path) -> None:
    required = [
        app_dir / "_internal" / "frontend" / "dist" / "index.html",
        app_dir / "_internal" / "backend" / "cheat" / "bundled" / "cheat" / "init" / "import.js",
        app_dir / "_internal" / "backend" / "cheat" / "vendor" / "install_rpgmaker_tools.py",
        app_dir / "_internal" / "backend" / "cheat" / "bundled" / "LICENSE-CheatUI.txt",
        app_dir / "_internal" / "backend" / "cheat" / "bundled" / "UPSTREAM.md",
        app_dir / "LICENSE",
    ]
    # PyInstaller 6 onedir puts datas under _internal；兼容旧版平铺布局
    missing = []
    for path in required:
        if path.is_file():
            continue
        fallback = (
            app_dir / path.relative_to(app_dir / "_internal") if "_internal" in path.parts else path
        )
        if not fallback.is_file():
            missing.append(str(path.relative_to(app_dir)))
    if missing:
        raise SystemExit("便携包缺少必要资源: " + ", ".join(missing))
    for forbidden in ("config.json", "secrets.json", "data/translator.db"):
        if (app_dir / forbidden).exists() or (app_dir / "_internal" / forbidden).exists():
            raise SystemExit(f"便携包不应包含运行时敏感文件: {forbidden}")


def write_checksums(paths: list[Path]) -> Path:
    lines = []
    for path in paths:
        if path and path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            lines.append(f"{digest}  {path.name}")
    out = BUILD / "SHA256SUMS.txt"
    # newline="\n" 是必须的：Windows 上默认会把 \n 翻成 \r\n，`sha256sum -c` 会拿
    # "xxx.zip\r" 当文件名去读，报一句误导人的 No such file or directory。
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("校验文件:", out)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-frontend", action="store_true")
    parser.add_argument("--source-only", action="store_true")
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    ensure_frontend(args.skip_frontend)
    outputs = [build_source_release()]
    if not args.source_only:
        bundle = build_bundle()
        if bundle:
            outputs.append(bundle)
    write_checksums(outputs)


if __name__ == "__main__":
    main()
