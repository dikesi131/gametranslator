"""游戏资源（CG/音频/视频）一键提取核心。

与文本适配器共用引擎识别（engines.detect_engine），按引擎分发：
- rpgmaker-mv/mz  → rmmv.py  （明文复制 + 16 字节头弱加密解密，按 magic 还原真实扩展名）
- pgmmv           → pgmmv.py （enc 头 + Twofish 逐文件解密，复用 engines.pgmmv.crypto）
- unity-mono/il2cpp → unity.py（AssetStudioMod CLI 导出；资源与脚本后端无关，IL2CPP 同样可用）
- tyrano / godot    → 暂不支持（Godot PCK 可先用外部工具解包；Tyrano .asar 可直接按 zip/asar 解包资源）

输出结构：out_dir/{cg,audio,video}/…（RMMV/PGMMV 保留原相对子目录）
入口：extract_media()；CLI 封装见 scripts/media_extract.py，未来工作台 API 可直接复用。
"""

from pathlib import Path

from backend.i18n import t

from ..engines import detect_engine

ALL_KINDS = ("cg", "audio", "video")


def sniff_ext(data: bytes, fallback: str) -> str:
    """按文件头 magic 判断真实扩展名（解密后原扩展名可能不可信）"""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"OggS"):
        return ".ogg"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm"
    if data[:4] == b"RIFF":
        if data[8:12] == b"WAVE":
            return ".wav"
        if data[8:12] == b"AVI ":
            return ".avi"
    if len(data) > 12 and data[4:8] == b"ftyp":
        return ".m4a" if data[8:11] == b"M4A" else ".mp4"
    if data[:3] == b"ID3" or (len(data) > 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return ".mp3"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    return fallback


def extract_media(
    game_dir, out_dir, kinds=ALL_KINDS, options=None, progress=None, cancel=None
) -> dict:
    """一键提取游戏资源。

    参数:
        game_dir : 游戏根目录（自动识别引擎）
        out_dir  : 输出目录（自动创建 cg/audio/video 子目录）
        kinds    : ("cg","audio","video") 子集
        options  : 引擎特定选项（unity: audio_format/image_format/assetstudio_cli/settings）
        progress : 可选回调 progress(stage:str, done:int, total:int)
        cancel   : 可选回调，返回 True 时中止（report 带 cancelled=True，保留已产出文件）
    返回: report dict {engine, out_dir, cg:{files,bytes,...}, audio:{...}, video:{...}, errors}
    """
    eid, _ = detect_engine(game_dir)
    if eid is None:
        raise ValueError(
            t("无法识别引擎（支持 RPG Maker MV/MZ、PGMMV、Unity）: {game_dir}", game_dir=game_dir)
        )
    if eid in ("tyrano", "godot"):
        raise ValueError(
            t(
                "引擎 {eid} 暂不支持资源一键提取；请用对应解包工具（asar / GodotPCKTool / GDRE Tools）",
                eid=eid,
            )
        )
    kinds = tuple(k for k in ALL_KINDS if k in set(kinds))
    if not kinds:
        raise ValueError(t("kinds 为空"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    options = options or {}

    if eid.startswith("rpgmaker"):
        from . import rmmv

        return rmmv.extract(game_dir, out, kinds, options, progress, eid, cancel)
    if eid == "pgmmv":
        from . import pgmmv

        return pgmmv.extract(game_dir, out, kinds, options, progress, eid, cancel)
    from . import unity

    return unity.extract(game_dir, out, kinds, options, progress, eid, cancel)
