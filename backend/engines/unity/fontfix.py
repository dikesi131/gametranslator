"""Unity Font 资产替换：把 Font 的 m_FontData 换成指定 TTF 字节。

原理（已在 DAINSLAVE / Unity 6000.2.9f1 实测验证）：
- TMP SDF 字体为 Dynamic 模式时，运行时从 Font 资产内嵌的 TTF 光栅化字形
- Font 是 Unity 原生类型，UnityPy 自带 typetree，可读可写（MonoBehaviour 因
  TypeTree 剥离不可写，但 Font 不受影响）
- 换掉 m_FontData 后 SDF 引用关系不变，新字体字符集即刻生效
"""

from backend.i18n import t

DEFAULT_SKIP_FONTS = {"LiberationSans", "Arial", "LegacyRuntime", "Unity SDF"}


def replace_font_bytes(data: bytes, ttf: bytes, names=None, skip=DEFAULT_SKIP_FONTS):
    """替换序列化文件字节中的 Font 资产数据。

    参数:
        data: 序列化文件（.assets/level*）原始字节
        ttf:  新字体文件字节（建议 glyf 轮廓的 TTF）
        names: 只替换这些 m_Name 的 Font（None = 除 skip 外全部）
        skip:  永不替换的引擎默认字体名
    返回: (changed, new_bytes, report_list)
    """
    import io

    import UnityPy

    try:
        env = UnityPy.load(io.BytesIO(data))
    except Exception:
        env = None
    if env is None:
        # 兜底：个别版本对 BytesIO 支持异常时退回临时文件
        import tempfile
        from pathlib import Path

        with tempfile.NamedTemporaryFile(suffix=".assets", delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            env = UnityPy.load(str(tmp_path))
            return _do_replace(env, ttf, names, skip)
        finally:
            tmp_path.unlink(missing_ok=True)
    return _do_replace(env, ttf, names, skip)


def _do_replace(env, ttf, names, skip):
    report = []
    changed = False
    sf = None
    for obj in env.objects:
        if obj.type.name != "Font":
            continue
        try:
            tree = obj.read_typetree()
        except Exception as e:
            report.append(f"读取失败 pathID={obj.path_id}: {e}")
            continue
        name = tree.get("m_Name", "?")
        if name in skip or (names and name not in names):
            continue
        tree["m_FontData"] = bytearray(ttf)
        try:
            obj.save_typetree(tree)
        except Exception:
            tree["m_FontData"] = list(ttf)
            obj.save_typetree(tree)
        report.append(f"已替换: {name}")
        changed = True
        sf = obj.assets_file
    if not changed or sf is None:
        return False, b"", report
    out = None
    for kwargs in ({"packer": "original"}, {}):
        try:
            r = sf.save(**kwargs)
            if isinstance(r, (bytes, bytearray, memoryview)):
                out = bytes(r)
                break
        except TypeError:
            continue
    if out is None:
        raise RuntimeError(t("UnityPy 无法保存字体修改后的文件"))
    return True, out, report
