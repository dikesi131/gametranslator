"""Electron asar 归档格式的纯 Python 最小实现（读 / 替换重打包 / 全解包 / 目录打包）。

格式（electron/asar）：
- 16 字节头：4 个 LE uint32 = (4, header_size+8, 4, header_size)
- header_size 字节的头 JSON（不足 4 对齐补空格，size 含填充）：
  {"files": {name: {"size","offset",...} 或 {"files": {...}} 或 {"unpacked":true,...}}}
- 数据 blob 自 16+header_size 起；offset 相对 blob 起点
- unpacked:true 的条目不在 blob 内，位于同级 <asar名>.unpacked/ 目录同相对路径

本模块只依赖标准库；重打包为流式（逐文件拷贝区间），内存占用与单文件大小同级。
"""

import json
import shutil
import struct
from pathlib import Path

from backend.i18n import t

CHUNK = 1024 * 1024


class AsarError(ValueError):
    pass


def _read_header(path):
    with open(path, "rb") as f:
        pre = f.read(16)
        if len(pre) < 16:
            raise AsarError(t("不是 asar 文件（过短）: {path}", path=path))
        _, _, _, header_size = struct.unpack("<IIII", pre)
        raw = f.read(header_size)
    if len(raw) < header_size:
        raise AsarError(t("asar 头不完整: {path}", path=path))
    try:
        header = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as e:
        raise AsarError(t("asar 头 JSON 解析失败: {e}", e=e)) from e
    return header, 16 + header_size


def _walk(node, prefix, out):
    for name, meta in (node.get("files") or {}).items():
        rel = f"{prefix}{name}"
        if "files" in meta:
            _walk(meta, rel + "/", out)
        else:
            out.append((rel, meta))


def list_files(path):
    """返回 [(rel_posix, meta)]，meta 含 size/offset 或 unpacked"""
    header, _ = _read_header(path)
    out = []
    _walk(header, "", out)
    return out


def read_file(path, rel):
    """读取包内单个文件字节"""
    header, blob = _read_header(path)
    node = header
    for part in rel.split("/"):
        node = (node.get("files") or {}).get(part)
        if node is None:
            raise AsarError(t("asar 内不存在: {rel}", rel=rel))
    if "files" in node:
        raise AsarError(t("是目录不是文件: {rel}", rel=rel))
    if node.get("unpacked"):
        return (Path(path).with_name(Path(path).name + ".unpacked") / rel).read_bytes()
    off, size = int(node["offset"]), int(node["size"])
    with open(path, "rb") as f:
        f.seek(blob + off)
        return f.read(size)


def extract_all(path, out_dir, predicate=None, progress=None):
    """全解包（predicate(rel)->bool 过滤）；返回解出文件数"""
    out_dir = Path(out_dir)
    n = 0
    files = [fr for fr in list_files(path) if not predicate or predicate(fr[0])]
    for i, (rel, _meta) in enumerate(files):
        if progress and (i % 50 == 0 or i == len(files) - 1):
            progress(rel, i + 1, len(files))
        data = read_file(path, rel)
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        n += 1
    return n


def _pack_header_json(header):
    raw = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pad = (-len(raw)) % 4
    raw += b" " * pad
    pre = struct.pack("<IIII", 4, len(raw) + 8, 4, len(raw))
    return pre + raw


def _new_file_node(size, offset):
    return {"size": size, "offset": str(offset)}


def pack_tree(tree_dir, out_asar):
    """把目录打包为 asar（测试与 dir→asar 场景）"""
    tree_dir = Path(tree_dir)
    header = {"files": {}}
    blobs = []
    pos = 0

    def add(dirpath, node):
        nonlocal pos
        node["files"] = {}
        for p in sorted(dirpath.iterdir(), key=lambda x: x.name):
            if p.is_dir():
                child = {}
                add(p, child)
                node["files"][p.name] = child
            else:
                data = p.read_bytes()
                node["files"][p.name] = _new_file_node(len(data), pos)
                blobs.append(data)
                pos += len(data)

    add(tree_dir, header)
    out_asar = Path(out_asar)
    out_asar.parent.mkdir(parents=True, exist_ok=True)
    with open(out_asar, "wb") as f:
        f.write(_pack_header_json(header))
        for b in blobs:
            f.write(b)
    return out_asar


def repack_with_replacements(src_asar, out_asar, replacements, progress=None):
    """流式重打包：replacements={rel_posix: 新字节}，其余文件原样拷贝区间。

    unpacked 条目从源 unpacked 目录复制到目标 unpacked 目录，头标记保留。
    返回 (替换命中数, 未命中的 replacements 键列表)
    """
    src_asar = Path(src_asar)
    out_asar = Path(out_asar)
    header, blob = _read_header(src_asar)
    src_unpacked = src_asar.with_name(src_asar.name + ".unpacked")
    out_unpacked = out_asar.with_name(out_asar.name + ".unpacked")

    pending = dict(replacements)
    hits = 0
    new_header = {"files": {}}
    out_asar.parent.mkdir(parents=True, exist_ok=True)

    # 第一遍：构建新头（offset 相对 blob 起点，与头长度无关）+ 拷贝计划
    plan = []
    pos = 0

    def walk(src_node, dst_node, prefix):
        nonlocal pos, hits
        dst_node["files"] = {}
        for name, meta in (src_node.get("files") or {}).items():
            rel = f"{prefix}{name}"
            if "files" in meta:
                child = {}
                walk(meta, child, rel + "/")
                dst_node["files"][name] = child
                continue
            if meta.get("unpacked"):
                dst_node["files"][name] = dict(meta)
                plan.append(("unpacked", rel, None))
                continue
            if rel in pending:
                data = pending.pop(rel)
                hits += 1
                dst_node["files"][name] = _new_file_node(len(data), pos)
                plan.append(("repl", rel, data))
                pos += len(data)
            else:
                off, size = int(meta["offset"]), int(meta["size"])
                dst_node["files"][name] = _new_file_node(size, pos)
                plan.append(("copy", rel, (off, size)))
                pos += size

    walk(header, new_header, "")
    head_bytes = _pack_header_json(new_header)

    # 第二遍：写头 + 按计划流式写 blob
    with open(src_asar, "rb") as fin, open(out_asar, "wb") as fout:
        fout.write(head_bytes)
        for kind, rel, payload in plan:
            if kind == "unpacked":
                if src_unpacked.is_dir() and (src_unpacked / rel).is_file():
                    dst = out_unpacked / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_unpacked / rel, dst)
                continue
            if kind == "repl":
                fout.write(payload)
                continue
            off, size = payload
            fin.seek(blob + off)
            left = size
            while left > 0:
                chunk = fin.read(min(CHUNK, left))
                if not chunk:
                    raise AsarError(t("blob 截断: {rel}", rel=rel))
                fout.write(chunk)
                left -= len(chunk)
            if progress:
                progress(rel, size, len(plan))
    return hits, sorted(pending)
