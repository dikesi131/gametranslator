"""Godot PCK (GDPC) 读取/重打包（未加密、未压缩，Godot 4 布局）。

参考 Godot 引擎（MIT）PCK 格式及实测 Godot 4.7.1 导出包：
- 头部 0x70 字节：magic/pack_version/engine version/flags/file_base/dir_offset
- file_base 之后为文件数据（16 字节对齐），offset 相对 file_base
- 目录位于文件末尾：count + (path_len, path, offset, size, md5, flags)
"""

import hashlib
import os
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path

from backend.i18n import t

MAGIC = b"GDPC"
HEADER_SIZE = 0x70
ALIGN = 16


class PckError(ValueError):
    pass


@dataclass
class PckEntry:
    path: str
    offset: int
    size: int
    md5: bytes
    flags: int


@dataclass
class PckArchive:
    path: Path
    header: bytes
    pack_version: int
    version: tuple
    flags: int
    file_base: int
    dir_offset: int
    entries: list

    def list_files(self):
        return [e.path for e in self.entries]

    def find(self, path):
        for e in self.entries:
            if e.path == path:
                return e
        return None

    def read_file(self, path_or_entry):
        entry = path_or_entry
        if isinstance(path_or_entry, str):
            entry = self.find(path_or_entry)
            if entry is None:
                raise PckError(t("PCK 中不存在文件: {path_or_entry}", path_or_entry=path_or_entry))
        with self.path.open("rb") as f:
            f.seek(self.file_base + entry.offset)
            data = f.read(entry.size)
        if len(data) != entry.size:
            raise PckError(t("PCK 读取不完整: {path}", path=entry.path))
        return data


def parse_pck(path) -> PckArchive:
    path = Path(path)
    with path.open("rb") as f:
        header = f.read(HEADER_SIZE)
        if len(header) < HEADER_SIZE or header[:4] != MAGIC:
            raise PckError(t("不是 Godot PCK 文件: {path}", path=path))
        pack_version, v_major, v_minor, v_patch, flags = struct.unpack_from("<5I", header, 4)
        file_base, dir_offset = struct.unpack_from("<QQ", header, 0x18)
        if file_base < 0x28 or dir_offset < file_base:
            raise PckError(t("不支持的 PCK 头布局: {path}", path=path))
        if flags & 1:
            raise PckError(t("PCK 目录已加密，暂不支持: {path}", path=path))
        f.seek(0)
        header = f.read(file_base)
        if len(header) != file_base:
            raise PckError(t("PCK 头部不完整: {path}", path=path))
        f.seek(dir_offset)
        count_raw = f.read(4)
        if len(count_raw) != 4:
            raise PckError(t("PCK 目录损坏: {path}", path=path))
        count = struct.unpack("<I", count_raw)[0]
        entries = []
        for _ in range(count):
            len_raw = f.read(4)
            if len(len_raw) != 4:
                raise PckError(t("PCK 目录条目不完整: {path}", path=path))
            plen = struct.unpack("<I", len_raw)[0]
            raw_path = f.read(plen)
            if len(raw_path) != plen:
                raise PckError(t("PCK 路径读取失败: {path}", path=path))
            path_text = raw_path.split(b"\x00", 1)[0].decode("utf-8")
            rest = f.read(36)
            if len(rest) != 36:
                raise PckError(t("PCK 条目元数据不完整: {path}", path=path))
            offset, size = struct.unpack_from("<QQ", rest, 0)
            md5 = rest[16:32]
            eflags = struct.unpack_from("<I", rest, 32)[0]
            if eflags & 1:
                raise PckError(t("PCK 文件已加密，暂不支持: {path_text}", path_text=path_text))
            entries.append(PckEntry(path_text, offset, size, md5, eflags))
    return PckArchive(
        path=path,
        header=header,
        pack_version=pack_version,
        version=(v_major, v_minor, v_patch),
        flags=flags,
        file_base=file_base,
        dir_offset=dir_offset,
        entries=entries,
    )


def _pad_len(n):
    return (n + 3) // 4 * 4


def _write_directory(f, entries):
    f.write(struct.pack("<I", len(entries)))
    for e in entries:
        raw = e.path.encode("utf-8")
        plen = _pad_len(len(raw))
        f.write(struct.pack("<I", plen))
        f.write(raw + b"\x00" * (plen - len(raw)))
        f.write(struct.pack("<QQ", e.offset, e.size))
        f.write(e.md5)
        f.write(struct.pack("<I", e.flags))


def _write_aligned(f, cur_offset):
    pad = (-cur_offset) % ALIGN
    if pad:
        f.write(b"\x00" * pad)
        cur_offset += pad
    return cur_offset


def repack_pck(archive: PckArchive, dest, replacements):
    """流式重打包 PCK；replacements: {内部路径: 新字节}。"""
    dest = Path(dest)
    replacements = dict(replacements or {})
    known = {e.path for e in archive.entries}
    missing = sorted(set(replacements) - known)
    if missing:
        raise PckError(t("PCK 中不存在待替换文件: {missing}", missing=missing[:5]))

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=dest.name + ".", suffix=".tmp", dir=dest.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    new_entries = []
    try:
        with archive.path.open("rb") as src, tmp.open("wb") as out:
            if len(archive.header) < archive.file_base:
                src.seek(0)
                out.write(src.read(archive.file_base))
            else:
                out.write(archive.header[: archive.file_base])
            cur = 0
            for entry in archive.entries:
                cur = _write_aligned(out, cur)
                offset = cur
                if entry.path in replacements:
                    data = replacements[entry.path]
                    out.write(data)
                    size = len(data)
                    md5 = hashlib.md5(data).digest()
                else:
                    src.seek(archive.file_base + entry.offset)
                    remain = entry.size
                    size = entry.size
                    digest = hashlib.md5()
                    while remain > 0:
                        chunk = src.read(min(1024 * 1024, remain))
                        if not chunk:
                            raise PckError(t("源 PCK 读取失败: {path}", path=entry.path))
                        out.write(chunk)
                        digest.update(chunk)
                        remain -= len(chunk)
                    md5 = digest.digest()
                new_entries.append(PckEntry(entry.path, offset, size, md5, entry.flags))
                cur += size
            cur = _write_aligned(out, cur)
            dir_offset = archive.file_base + cur
            _write_directory(out, new_entries)
            out.seek(0)
            header = bytearray(archive.header)
            struct.pack_into("<Q", header, 0x20, dir_offset)
            out.write(header)
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {
        "path": str(dest),
        "files": len(new_entries),
        "replaced": len(replacements),
        "dir_offset": dir_offset,
    }


def build_pck(files, dest, version=(4, 7, 1), flags=2, pack_version=4):
    """测试/工具用：用 {路径: bytes} 构造未加密 PCK。"""
    dest = Path(dest)
    header = bytearray(HEADER_SIZE)
    header[:4] = MAGIC
    struct.pack_into("<5I", header, 4, pack_version, *version, flags)
    struct.pack_into("<QQ", header, 0x18, HEADER_SIZE, 0)
    entries = []
    blobs = []
    cur = 0
    for path, data in files.items():
        pad = (-cur) % ALIGN
        if pad:
            blobs.append(b"\x00" * pad)
            cur += pad
        entries.append(PckEntry(path, cur, len(data), hashlib.md5(data).digest(), 0))
        blobs.append(data)
        cur += len(data)
    pad = (-cur) % ALIGN
    if pad:
        blobs.append(b"\x00" * pad)
        cur += pad
    dir_offset = HEADER_SIZE + cur
    struct.pack_into("<Q", header, 0x20, dir_offset)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as f:
        f.write(header)
        for blob in blobs:
            f.write(blob)
        _write_directory(f, entries)
    return dest
