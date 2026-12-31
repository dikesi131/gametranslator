"""Unity 资源提取：调用 AssetStudioMod CLI 导出 Texture2D/Sprite/AudioClip/VideoClip。

资源导出与脚本后端无关：Mono 与 IL2CPP 游戏同样可用（无需 assembly-folder）。
输出统一整理为 {cg,audio,video}/ 三类目录；文件名用 assetName @pathID 防重名。
"""

import re
import shutil
import subprocess
from pathlib import Path

from backend.i18n import t

from ..engines.unity.adapter import DATA_ROOT, UnityAdapter, find_assetstudio_cli

KIND_TYPES = {
    "cg": ("tex2d", "sprite"),
    "audio": ("audio",),
    "video": ("video", "movieTexture"),
}
# AssetStudioMod -g type 的输出目录名 → 本项目分类
TYPE_DIR_MAP = {
    "Texture2D": "cg",
    "Sprite": "cg",
    "AudioClip": "audio",
    "VideoClip": "video",
    "MovieTexture": "video",
}
PCT_RE = re.compile(r"\[(\d{1,3})%\]")
EXP_RE = re.compile(r"Exported \[(\d+)/(\d+)\]")


def extract(game_dir, out_dir, kinds, options, progress, engine_id, cancel=None):
    _root, data_dir = UnityAdapter.find_game_root(Path(game_dir))
    if data_dir is None:
        raise ValueError(t("未找到 Unity 数据目录: {game_dir}", game_dir=game_dir))
    cli = find_assetstudio_cli(options.get("settings"), options.get("assetstudio_cli"))

    types = []
    for k in kinds:
        # 循环变量不能叫 t：与 backend.i18n.t 冲突（F823/F402）
        for type_name in KIND_TYPES[k]:
            if type_name not in types:
                types.append(type_name)

    out_dir = Path(out_dir)
    staging = out_dir / "_unity_staging"
    staging.mkdir(parents=True, exist_ok=True)
    cache = DATA_ROOT / "as_cache_media"
    cache.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(cli),
        str(data_dir),
        "-m",
        "export",
        "-t",
        ",".join(types),
        "-g",
        "type",
        "-f",
        "assetName_pathID",
        "-o",
        str(staging),
        "--cache-dir",
        str(cache),
        "--log-level",
        "warning",
        "-r",
    ]
    if "audio" in types:
        cmd += ["--audio-format", options.get("audio_format", "wav")]
    if "tex2d" in types or "sprite" in types:
        cmd += ["--image-format", options.get("image_format", "png")]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    last_pct = -1
    finished = False
    cancelled = False
    tail: list = []
    for line in proc.stdout or []:
        tail.append(line)
        if len(tail) > 40:
            tail.pop(0)
        m = PCT_RE.search(line)
        if m:
            pct = int(m.group(1))
            if pct != last_pct and pct % 5 == 0:
                last_pct = pct
                if progress:
                    progress("加载/导出资产", pct, 100)
        m2 = EXP_RE.search(line)
        if m2 and progress:
            progress("导出文件", int(m2.group(1)), int(m2.group(2)))
        if "Finished exporting" in line:
            finished = True
        if cancel and cancel():
            cancelled = True
            break
    if cancelled:
        # 中止子进程；staging 中已导出的部分文件仍会整理到输出目录
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    else:
        proc.wait()
        if proc.returncode != 0 or not finished:
            shutil.rmtree(staging, ignore_errors=True)
            raise RuntimeError(
                t(
                    "AssetStudioMod 导出失败(rc={returncode}):\n{output}",
                    returncode=proc.returncode,
                    output="".join(tail)[-800:],
                )
            )

    report = {
        "engine": engine_id,
        "out_dir": str(out_dir),
        "errors": [],
        **{k: {"files": 0, "bytes": 0} for k in kinds},
    }
    if cancelled:
        report["cancelled"] = True
    for type_dir in sorted(p for p in staging.iterdir() if p.is_dir()):
        mapped = TYPE_DIR_MAP.get(type_dir.name)
        kind = mapped if mapped in kinds else None
        dest_root = (out_dir / kind) if kind else (out_dir / "other" / type_dir.name)
        for fp in sorted(type_dir.rglob("*")):
            if not fp.is_file():
                continue
            dest = dest_root / fp.relative_to(type_dir)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(fp), str(dest))
            if kind:
                report[kind]["files"] += 1
                report[kind]["bytes"] += dest.stat().st_size
    shutil.rmtree(staging, ignore_errors=True)
    return report
