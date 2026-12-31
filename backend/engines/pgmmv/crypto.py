"""PGMMV（Pixel Game Maker MV）资源加解密封装。

加密方案（社区 blluv/pgmm_decrypt 逆向，MIT）：
- info.json 的 key 字段（base64 → 16 字节密文）用 Weakfish-CBC（固定 IV）解出资源 key
- 资源文件："enc"(3B) + padding 长度(1B) + Twofish-CBC 密文（同 IV）；
  资源 key > 8 字节时按「明文长度 XOR key」派生每文件子 key
- 无 "enc" 头的文件即明文，直接透传（引擎按此头判断是否解密，因此回填可写明文）

解密实现优先使用 pgmdec（C 扩展，10MB 级秒解）；未安装时报错并给出安装命令。
"""

import base64
import json
from pathlib import Path

from backend.i18n import t

try:
    from pgmdec import decrypt_key as _decrypt_key
    from pgmdec import decrypt_resource_bytes as _decrypt_resource_bytes

    BACKEND = "pgmdec"
except ImportError:  # pragma: no cover
    BACKEND = None

INSTALL_HINT = (
    "缺少 PGMMV 解密组件 pgmdec（该游戏资源已加密）。请在 translator 目录执行：\n"
    "  uv sync --all-groups   # 自动安装当前平台（Windows/Linux x86_64）的预编译轮子\n"
    "若仍缺失：确认 Python 为 3.11（见 .python-version），或从源码安装：\n"
    "  uv pip install git+https://github.com/wqhanginge/PGMMV_Decrypter.git"
)


def require_backend():
    if BACKEND is None:
        raise RuntimeError(INSTALL_HINT)


def is_encrypted(data: bytes) -> bool:
    return data[:3] == b"enc"


def load_resource_key(info_json: Path) -> bytes:
    """从 info.json 读取并解密资源 key"""
    require_backend()
    info = json.loads(Path(info_json).read_text(encoding="utf-8"))
    enc_key = info.get("key")
    if not enc_key:
        raise RuntimeError(t("info.json 缺少 key 字段: {info_json}", info_json=info_json))
    return _decrypt_key(base64.b64decode(enc_key))


def decrypt_resource(data: bytes, key: bytes) -> bytes:
    """解密单个资源字节串；无 enc 头（明文）原样返回"""
    if not is_encrypted(data):
        return data
    require_backend()
    padding_len = data[3]
    return _decrypt_resource_bytes(data[4:], padding_len, key)


def decrypt_file(path: Path, key_loader) -> bytes:
    """读取资源文件并解密。key_loader 为零参 callable，仅在文件确实加密时才调用
    （惰性取 key：明文资源无需 info.json / pgmdec）。"""
    data = Path(path).read_bytes()
    if not is_encrypted(data):
        return data
    return decrypt_resource(data, key_loader())
