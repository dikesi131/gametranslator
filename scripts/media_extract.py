#!/usr/bin/env python3
"""游戏资源一键提取 CLI（CG / 音频 / 视频）。

支持引擎（自动识别）：
- RPG Maker MV/MZ：img/audio/movies，加密文件（.rpgmvp/.png_ 等）自动解密
- Pixel Game Maker MV：Resources/{img,audio,movies}，Twofish 自动解密
- Unity（Mono / IL2CPP 均可）：Texture2D/Sprite/AudioClip/VideoClip，经 AssetStudioMod 导出

用法（在 translator 目录下）：
    uv run python scripts/media_extract.py <游戏目录>
    uv run python scripts/media_extract.py <游戏目录> -o <输出目录> --kinds cg,audio
    uv run python scripts/media_extract.py <游戏目录> --audio-format none   # Unity 音频保留原格式
    uv run python scripts/media_extract.py <游戏目录> --image-format jpg    # Unity 图片转 jpg

默认输出目录：<游戏目录>_media（与游戏目录同级）
核心库：backend/media/（工作台 API 集成时复用同一实现）
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.media import ALL_KINDS, extract_media


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="media_extract.py",
        description="一键提取游戏 CG/音频/视频（RPG Maker MV/MZ、PGMMV、Unity）",
    )
    ap.add_argument("game_dir", help="游戏根目录（含引擎特征文件）")
    ap.add_argument("-o", "--output", default=None, help="输出目录（默认 <游戏目录>_media）")
    ap.add_argument("--kinds", default="cg,audio,video", help="提取类别，逗号分隔: cg,audio,video")
    ap.add_argument(
        "--audio-format",
        default="wav",
        choices=["wav", "none"],
        help="Unity AudioClip 输出格式（默认转 wav；none=保留原格式）",
    )
    ap.add_argument(
        "--image-format",
        default="png",
        choices=["png", "jpg", "webp", "bmp", "tga", "none"],
        help="Unity 图片输出格式（默认 png）",
    )
    ap.add_argument(
        "--assetstudio-cli", default=None, help="AssetStudioMod CLI 路径（默认自动发现）"
    )
    args = ap.parse_args(argv)

    game = Path(args.game_dir)
    if not game.is_dir():
        print(f"[error] 目录不存在: {game}", file=sys.stderr)
        return 2
    kinds = tuple(k.strip() for k in args.kinds.split(",") if k.strip())
    bad = [k for k in kinds if k not in ALL_KINDS]
    if bad or not kinds:
        print(f"[error] 非法 --kinds: {args.kinds}（可选 {','.join(ALL_KINDS)}）", file=sys.stderr)
        return 2
    out = Path(args.output) if args.output else game.parent / (game.name + "_media")

    state = {"t": 0.0}

    def progress(stage, done, total):
        now = time.time()
        if now - state["t"] >= 0.5 or done >= total:
            state["t"] = now
            pct = f"{done * 100 // total:>3}%" if total else "  ?"
            print(f"\r[{pct}] {stage} ({done}/{total})".ljust(88), end="", flush=True)

    print(f"游戏目录: {game}")
    print(f"输出目录: {out}")
    print(f"提取类别: {', '.join(kinds)}\n")
    t0 = time.time()
    try:
        report = extract_media(
            game,
            out,
            kinds,
            options={
                "audio_format": args.audio_format,
                "image_format": args.image_format,
                "assetstudio_cli": args.assetstudio_cli,
            },
            progress=progress,
        )
    except Exception as e:
        print(f"\n[error] {e}", file=sys.stderr)
        return 2

    print(f"\n\n引擎: {report['engine']}   耗时: {time.time() - t0:.1f}s")
    total_files = total_bytes = 0
    for k in kinds:
        st = report.get(k)
        if not st:
            continue
        total_files += st["files"]
        total_bytes += st["bytes"]
        extra = ""
        if "decrypted" in st:
            extra = f"（解密 {st['decrypted']} / 直拷 {st['copied']}）"
        print(f"  {k:<6} {st['files']:>6} 个文件  {st['bytes'] / 1048576:>9.1f} MB {extra}")
    print(f"  {'合计':<5} {total_files:>6} 个文件  {total_bytes / 1048576:>9.1f} MB")
    if report["errors"]:
        print(f"\n  错误 {len(report['errors'])} 条（前 10）:")
        for e in report["errors"][:10]:
            print("   -", e)
    print(f"\n完成 → {report['out_dir']}")
    return 0 if not report["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
