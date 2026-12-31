"""LZString Base64 编解码（与 RPG Maker MV 使用的 lz-string 算法兼容）。

纯 Python 实现，内部按 UTF-16 code unit 处理字符串，保证与 JS 的
`LZString.compressToBase64` / `decompressFromBase64` 结果一致。
算法最初来自 Pieroxy 的 lz-string（WTFPL），此处为独立 Python 移植。
"""

from __future__ import annotations

import struct

from backend.i18n import t

_BASE64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
_BASE64_REVERSE = {ch: idx for idx, ch in enumerate(_BASE64_ALPHABET)}


def _to_utf16_units(text: str) -> list[int]:
    raw = text.encode("utf-16-le", errors="surrogatepass")
    if not raw:
        return []
    return list(struct.unpack(f"<{len(raw) // 2}H", raw))


def _from_utf16_units(units) -> str:
    if not units:
        return ""
    raw = struct.pack(f"<{len(units)}H", *units)
    return raw.decode("utf-16-le", errors="surrogatepass")


def compress_to_base64(text: str) -> str:
    """等价于 JS `LZString.compressToBase64(text)`。"""
    if text is None:
        return ""
    units = _to_utf16_units(text)
    if not units:
        # 空字符串时 _compress 仍会写出初始标记与结束符
        pass
    bits_per_char = 6
    dictionary: dict[tuple[int, ...], int] = {}
    to_create: set[tuple[int, ...]] = set()
    dict_size = 3
    num_bits = 2
    enlarge_in = 2
    out: list[str] = []
    data_val = 0
    data_pos = 0

    def emit_bit(bit: int) -> None:
        nonlocal data_val, data_pos
        data_val = (data_val << 1) | bit
        if data_pos == bits_per_char - 1:
            data_pos = 0
            out.append(_BASE64_ALPHABET[data_val])
            data_val = 0
        else:
            data_pos += 1

    def write_bits(value: int, count: int) -> None:
        for _ in range(count):
            emit_bit(value & 1)
            value >>= 1

    w: tuple[int, ...] = ()
    for unit in units:
        c = (unit,)
        if c not in dictionary:
            dictionary[c] = dict_size
            dict_size += 1
            to_create.add(c)
        wc = w + c
        if wc in dictionary:
            w = wc
            continue

        if w in to_create:
            if w[0] < 256:
                write_bits(0, num_bits)
                write_bits(w[0], 8)
            else:
                write_bits(1, num_bits)
                write_bits(w[0], 16)
            enlarge_in -= 1
            if enlarge_in == 0:
                enlarge_in = 1 << num_bits
                num_bits += 1
            to_create.remove(w)
        else:
            write_bits(dictionary[w], num_bits)
        enlarge_in -= 1
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1
        dictionary[wc] = dict_size
        dict_size += 1
        w = c

    if w:
        if w in to_create:
            if w[0] < 256:
                write_bits(0, num_bits)
                write_bits(w[0], 8)
            else:
                write_bits(1, num_bits)
                write_bits(w[0], 16)
            enlarge_in -= 1
            if enlarge_in == 0:
                enlarge_in = 1 << num_bits
                num_bits += 1
            to_create.remove(w)
        else:
            write_bits(dictionary[w], num_bits)
        enlarge_in -= 1
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1

    write_bits(2, num_bits)
    while True:
        data_val = data_val << 1
        if data_pos == bits_per_char - 1:
            out.append(_BASE64_ALPHABET[data_val])
            break
        data_pos += 1

    res = "".join(out)
    rem = len(res) % 4
    if rem == 1:
        return res + "==="
    if rem == 2:
        return res + "=="
    if rem == 3:
        return res + "="
    return res


def decompress_from_base64(data: str) -> str:
    """等价于 JS `LZString.decompressFromBase64(data)`。"""
    if data is None:
        return ""
    if data == "":
        return ""
    length = len(data)
    values = []
    for ch in data:
        val = _BASE64_REVERSE.get(ch)
        if val is None:
            raise ValueError(t("非法 Base64 字符: {ch!r}", ch=ch))
        values.append(val)
    return _from_utf16_units(_decompress(length, 32, values))


def _decompress(length: int, reset_value: int, values: list[int]):
    dictionary: dict[int, tuple[int, ...]] = {0: (0,), 1: (1,), 2: (2,)}
    enlarge_in = 4
    dict_size = 4
    num_bits = 3
    data_index = 1
    data_val = values[0] if values else 0
    data_pos = reset_value

    def read_bits(count: int) -> int:
        nonlocal data_val, data_pos, data_index
        bits = 0
        power = 1
        for _ in range(count):
            resb = data_val & data_pos
            data_pos >>= 1
            if data_pos == 0:
                data_pos = reset_value
                data_val = values[data_index] if data_index < length else 0
                data_index += 1
            if resb > 0:
                bits |= power
            power <<= 1
        return bits

    next_code = read_bits(2)
    if next_code == 0:
        c = (read_bits(8),)
    elif next_code == 1:
        c = (read_bits(16),)
    elif next_code == 2:
        return ()
    else:
        raise ValueError(t("LZString 数据头非法"))

    dictionary[3] = c
    w = c
    result = [c]

    while True:
        if data_index > length:
            raise ValueError(t("LZString 数据被截断"))
        code = read_bits(num_bits)
        if code == 0:
            char = (read_bits(8),)
            dictionary[dict_size] = char
            code = dict_size
            dict_size += 1
            enlarge_in -= 1
        elif code == 1:
            char = (read_bits(16),)
            dictionary[dict_size] = char
            code = dict_size
            dict_size += 1
            enlarge_in -= 1
        elif code == 2:
            return tuple(u for entry in result for u in entry)

        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1

        if code in dictionary:
            entry = dictionary[code]
        elif code == dict_size:
            entry = (*w, w[0])
        else:
            raise ValueError(t("LZString 字典索引非法"))

        result.append(entry)
        dictionary[dict_size] = (*w, entry[0])
        dict_size += 1
        enlarge_in -= 1
        w = entry
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1
