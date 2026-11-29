"""引擎适配器接口。

新增引擎支持（如吉里吉里/Ren'Py）：
1. 在 engines/<name>/ 下实现 EngineAdapter 的三个方法
2. 注册到 engines/__init__.py 的 ADAPTERS 列表
"""


class EngineAdapter:
    id = ""  # 引擎标识，如 "rpgmaker-mv"
    ids = ()  # 该适配器支持的全部引擎标识
    label = ""  # 展示名

    @classmethod
    def detect(cls, game_dir):
        """检测目录是否为本适配器支持的游戏。返回引擎 id 字符串或 None。"""
        raise NotImplementedError

    def extract(self, game_dir, options=None):
        """提取文本。返回 (entries, meta)：
        entries = [{kind, file, json_path, context, source}, ...]
        meta    = {game_title: ...} 等附加信息
        """
        raise NotImplementedError

    def inject(self, game_dir, entries, out_dir=None, mode="patch", options=None):
        """回填译文。entries 需含 kind/file/json_path/source/translation。
        mode="patch": 只把发生修改的文件写到 out_dir/data/（增量补丁）
        mode="game" : 直接覆盖游戏目录内的数据文件
        options: 引擎特定选项 dict（如 Unity 的 formats/font_ttf/lang）
        返回 {files_written, entries_applied, errors, out_dir}
        """
        raise NotImplementedError
