# tests — 跨平台回归测试

不使用 pytest。每个文件都是独立脚本，直接运行：

```sh
cd translator
uv run python tests/test_e2e.py
```

每个 API 测试都会通过 `tests/_server.py` 在空闲端口拉起一个隔离后端
（临时 SQLite + 临时 `config.json`），并使用本地 mock LLM；**不需要真实 API key，
也不会触碰 `data/translator.db` 或 `config.json`**。

## 测试文件

| 文件 | 覆盖内容 |
|---|---|
| `test_e2e.py` | 设置 → 建项目 → 提取 → 人工翻译 → 术语表 → 机翻 → 导出 → 回填 → 补丁回读 → TM |
| `test_new_features.py` | 目录浏览、MTool 导出、术语表批量导入与冲突裁决 |
| `test_settings_persistence.py` | `config.json` 双写/恢复、机翻跳过分类 |
| `test_pgmmv.py` | PGMMV 识别、明文提取/回填、letterLayout、补丁回读 |
| `test_tyrano.py` | asar 读写、散目录/asar 游戏提取与回填 |
| `test_godot.py` | Godot PCK 解析/流式重打包、`.ks`+JSON 提取回填、真实游戏只读重打包冒烟 |
| `test_unity.py` | AutoTranslator 缓存、识别/启发式、等长补丁、真实游戏注入 |
| `test_il2cpp.py` | IL2CPP DummyDll 编排（Il2CppDumper 两种参数风格）、缓存复用与错误提示 |
| `test_cheat.py` | Cheat UI 状态/安装/预览/强制升级/内置增强版/卸载隔离（MV/MZ，临时合成游戏） |
| `test_cheat_save.py` | MV/MZ 存档编解码（LZString/zlib）、读取/编辑/校验/备份/恢复 |
| `test_cheat_numeric.py` | Unity ES3/JSON 数值扫描与定点替换、Proton LocalLow 发现、读取/修改/自动备份/恢复 API |
| `test_productization.py` | 本地 token 鉴权（query token 拒绝）、密钥/keyring 优先/迁移、诊断包脱敏、首次启动向导/工具检测、回填预览/验证/备份/强制确认回滚、QA、概览与任务中心、旧布局数据迁移 |
| `test_inject_engines.py` | PGMMV / Unity / Tyrano（散目录+asar）/ Godot PCK 回填预览、验证、备份、回滚与预览过期保护 |
| `test_workbench_features.py` | 条目上下文与术语/TM建议、查找替换预览/数量校验、翻译估算与失败重试、QA 规则禁用/缓存、异步回填任务与 preview_id 复用 |
| `test_i18n_frontend.py` | 运行 `scripts/check_i18n.mjs`：阶段 A 核心界面 `$t/t` key 在 zh-CN/en/ja 三语字典中完整覆盖、无英文未翻译项 |
| `test_cheat_enhancements.py` | 增强版资产/导航/MDI 图标检查 + Node 运行 `tests/js/cheat_enhancements.test.mjs`（回想事件扫描/条件与批量满足/解锁状态、存档备份、数值锁定、数据库/原始 JSON） |
| `test_media.py` | RMMV 加解密、PGMMV 明文透传、真实游戏 CG 导出 |
| `test_media_api.py` | 资源提取后台任务 API |
| `test_free_web.py` | 免费翻译 provider 解析、占位符保护、拒译识别、链式降级（默认不联网） |
| `test_hendrix.py` | RPG Maker Hendrix CSV 合并/写入/备份、布局检测、安装器参数与调用 |
| `test_engine_detect.py` | MV/MZ 判定（优先 `rpg_core.js` / `rmmz_*.js`） |
| `test_names.py` | MV/MZ 说话人名字扫描、过滤命令标签、合并 CSV |
| `test_imports.py` | MTool JSON / game_messages.csv / TSV 解析、预览与导入 API |
| `test_inventory.py` | 游戏库扫描与汉化状态识别（内置中文/补丁/MTool/不支持等） |
| `test_unity_streaming.py` | Unity StreamingAssets `ID=text` 语言表解析/写回、噪声过滤 |
| `test_coverage.py` | Hendrix CSV 精确/片段覆盖率统计、未覆盖导出 |

## 环境变量

真实游戏路径只在本机 shell 中提供，**不要写进仓库**。未设置时对应测试自动跳过。

| 变量 | 用途 |
|---|---|
| `GT_TEST_ROOT` | 合成夹具根目录（默认 `tempfile.gettempdir()/gt-test-fixtures`） |
| `GT_TEST_UNITY_GAME` | Unity Mono 游戏根目录（真实提取/注入测试） |
| `GT_TEST_PGMMV_GAME` | 加密的 PGMMV 游戏根目录 |
| `GT_TEST_TYRANO_GAME` | asar 版 Tyrano 游戏根目录 |
| `GT_TEST_GODOT_GAME` | Godot PCK 游戏根目录（真实提取 + 临时目录重打包冒烟，不写原 PCK） |
| `GT_TEST_FONT` | 字体替换测试用的 TTF/TTC 路径 |
| `GT_TEST_ONLINE` | 设为 `1` 时允许 `test_free_web.py` 做一次真实免费接口冒烟 |

示例（路径按本机实际情况替换，仅当前 shell 生效）：

```sh
export GT_TEST_UNITY_GAME=/path/to/unity-game
export GT_TEST_FONT=/path/to/font.ttf
uv run python tests/test_unity.py
```

## 约定

- 测试产物写在系统临时目录；`data/` 下的 Unity dump 缓存已被 gitignore
- `tests/js/` 下的 ESM 测试由 Python 包装脚本调用 Node（`--experimental-default-type=module`）；无 node 时跳过 JS 部分
- 不要提交真实游戏路径、API key、截图或游戏文件
- `test_*_GAME` 指向的游戏目录只读；回填测试一律使用 `patch` 模式输出到临时目录
- 新增测试优先复用 `_server.py` 的隔离实例与 mock LLM
