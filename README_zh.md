# Game Translator — 游戏汉化工作台

> **[English](README.md)** | 中文

「提取 → 机翻 → 校对 → 回填」一体化的本地 Web 应用。当前支持 **RPG Maker MV/MZ**、**Pixel Game Maker MV**、**Unity（Mono / IL2CPP）**、**TyranoScript** 与 **Godot（PCK 内 Tyrano .ks / JSON）**，引擎适配层可扩展至其他引擎（吉里吉里/Ren'Py/Unreal…）。

技术栈：FastAPI + SQLite 后端 · Vue 3 + Element Plus 前端 · OpenAI 兼容翻译接口。

## 环境要求

- [uv](https://docs.astral.sh/uv/)（负责 Python 工具链；`.python-version` 锁定 **CPython 3.11**，`vendor/` 里的 `pgmdec` 轮子只覆盖 CPython 3.11 的 win_amd64/linux_x86_64，macOS 上要做 PGMMV 解密需自行从源码编译）
- **Node.js 22+** 与 npm——仅在需要自行构建 `frontend/dist` 时用到；发布压缩包已内置
- 桌面环境与浏览器（应用会自动打开 `http://127.0.0.1:8765`）

Windows、Linux、macOS（含 Apple Silicon）均可运行；各引擎的平台差异见[已知边界](#已知边界)。AssetStudioMod、Il2CppDumper 等外部工具**不随仓库分发**，见快速开始下方的说明。

## 快速开始

```sh
cd translator
uv sync                              # Python 依赖（fastapi / uvicorn / httpx + dev 工具）
cd frontend
npm install
npm run build                        # 构建产物输出到 frontend/dist
cd ..
uv run python run.py                 # 自动打开 http://127.0.0.1:8765
```

开发模式（前端热更新）：

```sh
uv run python run.py --reload --no-browser   # 后端 :8765
cd frontend && npm run dev                   # 前端 :5173（/api 自动代理到 8765）
```

代码质量工具（dev 依赖组，uv 管理）：

```sh
uv run ruff check backend run.py    # lint
uv run ruff format backend run.py   # 格式化
uv run ty check backend             # 类型检查
```

> 独立部署提示：RMMV 提取脚本已内置于仓库；Unity 提取需自行下载 [AssetStudioMod](https://github.com/aelurum/AssetStudioMod) CLI 并在「设置 → 引擎工具」填写路径（或放入工作区 `tools/04-Unity/`）；IL2CPP 静态提取另需 [Il2CppDumper](https://github.com/Perfare/Il2CppDumper)（可执行文件或 .dll + dotnet，同样可放 `tools/04-Unity/` 自动发现）；Godot PCK 读写为内置纯 Python，无外部依赖。
>
> 跨平台提示：`uv sync` 会从 `vendor/` 安装当前平台对应的 `pgmdec` 轮子（Linux x86_64 / Windows x64，CPython 3.11）。Linux/macOS 做 Unity 静态提取需官方 AssetStudioMod CLI（net10 构建）+ .NET 10 Runtime；Linux 下 Il2CppDumper 可用 .dll 版配合 dotnet 运行（在设置填写 dotnet 路径）。BepInEx/XUnity AutoTranslator 运行时补丁仅支持 Windows；Linux 原生请用等长/字体静态方案，或用 Proton 运行游戏。
>
> 安全与首次启动：首次运行会显示设置向导并检测外部工具。API Key **绝不写入** `config.json` 或数据库；由于 `keyring` 并非声明依赖，各系统默认使用与配置文件同目录、权限 0600 的 `secrets.json`（已在 `.gitignore` 中），自行安装 `keyring` 后设 `GT_SECRET_BACKEND=keyring` 才会改用系统密钥链。本地服务只监听 `127.0.0.1`，启动器通过 URL **hash 片段**传入随机 API token（不会发送到服务端/访问日志），API 请求使用 `X-GT-Token` 请求头，下载通过带鉴权的 Blob 请求完成。另有轮转日志脱敏与「设置 → 导出诊断包」。
>
> 发布打包：`uv run python scripts/build_release.py` 生成源码发布 zip（含 `frontend/dist` 与许可证，排除 `config.json`/`data/`）；安装 PyInstaller 后在 Windows 上运行可额外生成免安装便携包（`portable.flag` 将数据保存在程序同级 `data/`）。GitHub Actions `release.yml` 提供 Linux 测试与 Windows 便携包构建模板。

## 使用流程

1. **设置**页：选预设或填 Base URL / API Key / 模型名（任何 OpenAI 兼容接口：DeepSeek、GPT、通义、硅基流动、本地 Ollama+sakura 等），点「测试连接」确认。设置**双层持久化**：数据库 + `config.json`（重置数据库或迁移机器后，启动时自动从文件恢复，无需重新配置）
2. **游戏库**页：输入目录（如 `~/telegames`）扫描，列出每个游戏的引擎与汉化状态（已内置中文 / 已打中文补丁 / 运行时 CSV / 有 MTool 翻译文件待导入 / 部分汉化 / 未汉化 / 暂不支持）及判断依据；可直接加入项目或打开已有项目。扫描会检查 `StreamingAssets/Lang`、BepInEx/插件 README、`game_messages.csv`、`翻译文件.json`、Cheat UI 版本、Godot PCK 内 `.ks`/JSON、假名比例等
3. **项目**页新建项目：填游戏目录，或点「浏览」打开目录选择器选取（服务端浏览本机目录，可识别的 MV/MZ 游戏目录带标记）；自动识别引擎，创建后自动提取入库
   - **导入已有翻译**（项目行「导入」）：上传或选择 `翻译文件.json`（MTool）/ `game_messages.csv` / TSV；预览精确匹配与片段条目数（自动跳过 MTool 元数据），可导入项目条目、合并到游戏 CSV，或两者
   - **说话人名字**（RPG Maker）：扫描 MV 的 `\N<名字>` 标签与 MZ Show Text 说话人名，列出缺失项并合并进 `game_messages.csv`（运行时 → 说话人名字）
   - **Unity StreamingAssets 语言表**：`StreamingAssets/Lang/*.txt`（`ID = text`，含 `#` 注释与 `[section]`）会作为 `unity_lang` 提取；回填时勾选「语言表写回」可只替换 `=` 右侧并保留注释/BOM/换行。字体字符集（SDF/CharacterTable）和编辑器字段会自动作为噪声过滤
4. **工作台**：
   - 按 kind / 文件 / 状态 / 关键词筛选条目
   - 译文格点击即改、失焦自动保存（状态自动 → 已翻）
   - **Ctrl+Enter 快捷流转**：未翻（已输入译文）→ 已翻；机翻（修改确认后）→ 已校对；已翻/已校对状态仅保存文本、不再流转（业务上不允许回退或跳级）
   - **Ctrl+↑ / Ctrl+↓**：焦点跳到上一条/下一条译文格（页边界自动翻页，跳走时当前条自动保存），配合 Ctrl+Enter 可全程不离键盘完成校对
   - 「机翻全部未翻译」自动跳过设置中配置的分类（默认 script/plugin_command/comment/note 等非玩家可见文本，不浪费模型额度）；勾选条目后「机翻选中」不受跳过限制；进度实时显示、可停止
   - LLM 请求失败、超时、返回数量不符，或单条译文为空/疑似拒译时，自动降级到免费接口（Bing → MyMemory → Google，可在「设置 → 翻译降级」调整）。未配置 LLM 时也可以直接用免费接口机翻
   - 状态流转管理校对流程：`未翻 new → 机翻 mt → 已翻 done → 已校对 reviewed`
5. **术语表**：全局 + 项目两级；支持**批量导入** JSON（`{"原文": "译文"}` 字典或 term/translation/note 数组）与 CSV（术语,译名,备注，可带表头/BOM）。同一作用域内术语唯一：导入译文与现有不同（或文件内同术语多译法）时判定为**冲突**——系统预检后弹出裁决窗口，由用户选择保留哪个译文（支持一键全保留现有/全用导入），未裁决的冲突跳过不写入。批量机翻时自动注入提示词，保证译名统一
6. **回填**（项目页）：默认生成**增量补丁目录**（只写发生修改的 data/*.json，可直接打包分发）；也可选择直接覆盖游戏目录
7. **导出**：CSV（带 BOM，Excel 直开）/ JSON（含定位信息）/ **MTool 格式**（`{"原文": "译文"}` JSON；仅非 Unity 项目显示——MTool 不支持 Unity）/ **Hendrix CSV**（RPG Maker MV/MZ 的 `game_messages.csv`）
8. **运行时汉化（Hendrix，RPG Maker MV/MZ）**：项目页面板把译文合并进现有 `game_messages.csv`，并通过 `tools/01-RPGMaker/scripts/install_rpgmaker_tools.py` 安装/检查/卸载**本机提供的** Hendrix 插件。付费插件不会被打包或随补丁分发；路径可在「设置 → 引擎工具」配置。**覆盖率检查**会统计精确匹配 + Partial Matching 命中，列出未覆盖样例（残留日文），并可导出未覆盖 CSV。
9. **帮助手册**（左侧菜单）：面向新手的完整指南——汉化流程总览、快速上手、工作台快捷键、术语表/翻译记忆、资源提取、各引擎回填产物的部署与运行汉化版游戏的方法、常见问题
10. **项目流程概览与后台任务**：工作台顶部显示「提取 → 翻译 → 校对 → QA → 回填」步骤和推荐下一步；右上角后台任务中心统一显示提取/翻译/资源提取进度，支持取消与错误查看
11. **回填预览 / 验证 / 回滚**：回填前先「预览变更」（目标文件、新增/修改/无变化、条目数、错误）；直接覆盖游戏前自动备份涉及文件，执行后进行引擎级验证，并可在「回填历史」一键回滚
12. **跨引擎质量检查（QA）**：检查译文与原文相同、残留假名、控制符/占位符不一致、术语表漏用、同原文多译法、译文异常增长、首尾空白异常和未翻译条目；支持分类/级别过滤、跳转条目和导出 CSV；可在设置中禁用单条规则并调整长度告警倍数，概览/预览共享缓存摘要
13. **工作台增强**：选中条目查看「上下文与建议」（前后文、术语表、TM/同原文译法，点击替换或追加）；「查找替换」支持当前页/筛选/全部、原文/译文、字面量/正则、先预览再确认并校验匹配数量；批量机翻前显示条目/字符/批次估算，失败任务可「重试失败项」；**阶段 A 核心界面 i18n**已完成：导航、项目列表、工作台、设置、术语表、游戏库、导入/名字/作弊外层/回填历史/QA/向导/任务中心/项目流程支持简体中文 / English / 日本語切换，语言包拆分在 `frontend/src/i18n/locales/`，并带 `scripts/check_i18n.mjs` key 覆盖检查（Help 正文、Cheat UI 面板内部与后端错误文案留待阶段 B/C）
14. **回填沙箱与维护**：回填预览保留沙箱产物，执行时复用预览结果避免二次生成；预览/执行进入后台任务中心；游戏覆盖备份按 `inject_backup_keep` 自动清理，删除项目时清理对应备份；回填后文件被外部修改时回滚需 `force` 确认

## 架构

```text
translator/
├── pyproject.toml            # uv 项目配置（依赖 + ruff/ty 工具配置）
├── uv.lock                   # 依赖锁文件（应入库）
├── .python-version           # 3.11
├── run.py                    # 启动入口（--port/--no-browser/--reload）
├── backend/
│   ├── main.py               # FastAPI 应用，托管 frontend/dist
│   ├── db.py                 # SQLite：projects/entries/glossary/tm/settings
│   ├── engines/              # 引擎适配层（扩展点）
│   │   ├── base.py           #   EngineAdapter: detect / extract / inject
│   │   ├── jsonpath.py       #   json_path 构造/解析（各适配器共用）
│   │   ├── rpgmaker/         #   MV/MZ：提取 + 回填 + Hendrix CSV + 名字扫描 + 覆盖率检查
│   │   ├── pgmmv/            #   Pixel Game Maker MV：Twofish 解密 + locale 文本 + letterLayout 扩充
│   │   ├── unity/            #   Unity（Mono/IL2CPP）：AssetStudioMod + Il2CppDumper + StreamingAssets 语言表 + 回填策略
│   │   ├── tyrano/           #   TyranoScript：纯 Python asar 读写 + .ks 行级提取/回填（ks.py 与 Godot 共用）
│   │   └── godot/            #   Godot：纯 Python PCK 解析/流式重打包 + PCK 内 .ks/JSON 提取回填
│   ├── inventory.py          # 游戏库扫描：引擎 + 汉化状态识别（含 Cheat UI 版本）
│   ├── importer.py           # 导入 MTool JSON / game_messages.csv / TSV
│   ├── cheat/                # 作弊：内置 Translator Cheat UI 增强版（vendored MIT）安装 + MV/MZ / Unity ES3 存档编辑
│   ├── inject_ops.py         # 回填预览/验证/自动备份/一键回滚
│   ├── qa.py                 # 跨引擎翻译质量检查规则
│   ├── jobs.py               # 统一后台任务管理（进度/取消/错误）
│   ├── paths.py / secrets.py / local_auth.py  # 路径、密钥存储、本地 API token 鉴权
│   ├── media/                  # 资源提取核心（CG/音频/视频，三引擎分发，CLI 与工作台 API 共用）
│   ├── translate/            # 翻译提供商适配层（OpenAI 兼容 + 免费网页接口降级）
│   └── api/                  # REST 路由：projects/entries/glossary/translate/media/runtime/cheat/names/imports/inventory/settings
├── scripts/
│   └── media_extract.py        # 资源一键提取 CLI（自动识别引擎）
├── frontend/                 # Vue3 + Element Plus + Vite
│   └── src/views/            #   Projects / Workbench / Glossary / Settings / Help（帮助手册）
├── data/translator.db        # 运行时生成，删除即重置（设置可从 config.json 自动恢复；已 gitignore）
└── config.json               # 设置持久化文件（保存时同步写入；含 API key，已 gitignore）
```

## 核心设计

- **提取单一事实来源**：RMMV 适配器用 importlib 动态加载仓库内置的 `backend/engines/rpgmaker/rmmv_text_extractor.py`（环境变量 `GT_RMMV_EXTRACTOR` 可覆盖；开发工作区回退 `tools/01-RPGMaker/scripts/` 同名脚本），独立脚本与工作台行为永远一致
- **翻译记忆（TM）**：全局跨项目，精确命中直接复用（0 次 LLM 调用）；人工与机翻结果自动沉淀
- **机翻额度保护**：批量机翻默认跳过 `script`/`plugin_command`/`comment`/`note` 等分类（设置页「机翻跳过分类」可增删）；显式勾选条目翻译时不受限制；TM 命中优先于模型调用
- **回填安全**：
  - 条目按 json_path 降序应用 → 指令链增删不会造成后续定位索引位移
  - 多行文本（对话/滚动/注释/脚本）译文行数变化时，自动扩展/收缩 401/405/408/655 指令链
  - 输出保持 MV/MZ 原生紧凑 JSON（无空格、UTF-8 无 BOM），引擎可直接加载
  - 补丁模式绝不触碰游戏原文件
- **重新提取 = 增量合并**：游戏更新版本后再次提取，按 `(file, json_path, kind)` 匹配保留已有译文
- **PGMMV 支持**（Pixel Game Maker MV，角川动作引擎，注意不是 RPG Maker）：
  - 解密：`pgmdec`（Twofish-CBC + Weakfish key 解密，10MB 级 project.json 秒解；win/py3.11 由 uv 依赖自动安装）
  - 提取：`text.<locale>` 字典（textList 全局文本 + 场景/对象内嵌），kind=`text`，context 带 locale 与作用域名
  - 回填：译文原位覆盖源 locale 键（通常 ja_JP）；**自动扩充 letterLayout 字体字符集**（否则中文字形渲染缺失）；输出明文 project.json（引擎按 `enc` 文件头判断，无需重加密）
- **Unity（Mono / IL2CPP）支持**：
  - 提取：子进程调用 AssetStudioMod CLI（jsonDump + `--assembly-folder` 从游戏 DLL 还原 TypeTree），按「字段名白/黑名单 + CJK 值」启发式抽取 TMP `m_text`（kind=`unity_text`）与 SO 数据字段（kind=`unity_field`）
  - IL2CPP：配置 Il2CppDumper 后先生成 `DummyDll`（按 GameAssembly + metadata 指纹缓存，兼容经典位置参数与 AtiDev17 `-i/-m/-o` 两种风格），再把 `--assembly-folder` 指向 DummyDll 交给 AssetStudioMod；未配置 Dumper 时提示走 BepInEx 6 IL2CPP + AutoTranslator 运行时方案
  - 回填策略（可多选）：**AutoTranslator 缓存**（BepInEx 运行时翻译补丁，转义规则与 XUnity 的实际行为对齐，属自有实现、未复制其代码）/ **等长字节补丁**（译文与原文 UTF-8 等字节时直接改资产，实测游戏可正常加载）/ **字体替换**（UnityPy 换 Font 资产 m_FontData 为中文字体，解决 TMP Dynamic 字体豆腐块）/ **StreamingAssets 语言表写回**（`unity_lang`，保留注释与 BOM）。MTool 开发者已明确不支持 Unity，故不提供 MTool 产物
  - 依赖：AssetStudioMod CLI（`tools/04-Unity/` 已装，路径可在设置页配置）；IL2CPP 另需 Il2CppDumper（设置页或 `tools/04-Unity/Il2CppDumper*/`）
- **TyranoScript 支持**：
  - 提取：`data/scenario/*.ks` 逐行解析（对白行 kind=`tyrano_text`、`#说话人` kind=`tyrano_name`；行内 `[l]/[p]/[r]` 控制标签原位保留；自动排除 `scenario/old/` 备份与 `_preview` 预览稿）；数据在 `resources/app.asar` 内时按头 JSON 偏移只读 .ks，秒级完成
  - 回填：散目录布局输出译后 .ks 覆盖；asar 布局默认**流式重打包 app.asar**（仅重写被改 .ks），或 `layout="dir"` 全解包 app 覆盖目录（Electron 优先加载 app 目录，绕开 asar 完整性校验）
  - HTML 渲染无字体缺字问题；识别特征：`*_tyrano_data.sav` / `tyrano/`+`data/` / readme 自报 / asar 头含 tyrano 树
- **Godot 支持**：
  - 识别：游戏目录内 magic 为 `GDPC` 的未加密 `*.pck`（例如通过 tyrano_export/tyrano_bridge 打包的 Tyrano 场景）；游戏库扫描会解析 PCK 内 `.ks`/JSON 并按假名比例判断汉化状态
  - 提取：PCK 内 `tyrano/data/scenario/**/*.ks`（复用 Tyrano 行级解析，kind=`tyrano_text`/`tyrano_name`，排除 `old/` 与 `_preview`）以及 `data/chapters/`、`data/recollections/`、`minigame/run_game/data/stages/` JSON 中玩家可见的 `title`/`name`（kind=`godot_json`）
  - 回填：只替换译文涉及的 `.ks`/JSON，其余文件按原始字节流式拷贝并重算 offset/size/md5，更新目录偏移；补丁模式输出新 PCK + 安装说明，直接覆盖模式先备份 `.pck.bak-telegames`；未修改文件不重写、非法定位不会写出坏包
  - 限制：仅支持未加密/未压缩 PCK v4；加密 PCK 提示改用 GodotPCKExplorer / GDRE Tools
- **作弊 / Translator Cheat UI 增强版与存档编辑（RPG Maker MV/MZ）**：
  - 项目行「作弊」按钮打开对话框，分「作弊面板（Cheat UI 增强版）」和「存档编辑」两个页签
  - **内置 Translator Cheat UI 增强版**：以 MIT 许可的 Cheat UI v1.14.1 为底座构建的受控增强版，打包在 `backend/cheat/bundled/`（见 `UPSTREAM.md` / `LICENSE-CheatUI.txt`），单目录 `cheat/`、单 `main.js` loader、单 `main.js.bak-cheat` 备份，不再需要两套面板；设置项 `cheat_package_path` 仅作为高级外部覆盖
  - 增强功能：
    - **回想 / 事件助手**：扫描当前地图全部事件（含条件未满足的隐藏事件），显示页面条件/命令摘要/公共事件/脚本插件警告，支持关键词识别与跨地图扫描；可按**全部事件 / 全部疑似回想 / 已解锁回想 / 未解锁回想**筛选，事件列表显示已解锁/未解锁与未满足条件数；支持**一键满足当前地图全部疑似回想事件的出现条件**（合并去重快照，可一次恢复，不执行事件）；用户也可逐个选择事件执行**播放此事件页**、**满足出现条件**（开关/变量/局部开关；道具/角色需确认）、**传送到事件旁**、**查看事件分析**、**执行关联公共事件**，并可恢复助手修改过的条件快照；**不做批量播放/队列**
    - **存档备份 / 自动备份**：游戏内手动快照、每次游戏内存档后自动备份、定时自动备份、保留份数清理、整包/单文件恢复，恢复前自动创建安全备份（桌面 NW.js 可用）
    - **数值锁定扩展**：除原有金币/物品/开关变量/状态/计时器外，新增角色与敌人的 HP/MP/TP、角色等级/EXP、8 项能力值锁定，并新增「数值锁定」管理面板
    - **数据库编辑器扩展 + 原始 JSON 编辑器**：结构化新增角色/道具/武器/防具/状态/公共事件基础字段；原始 JSON 编辑器支持 15+ 数据表单记录编辑（含插件自定义字段）、校验、变更摘要、导入导出、重置；所有修改仅运行时覆盖并随存档保存，不修改游戏原始 `data/*.json`
  - 托管：检测已安装状态（未安装 / 上游 Cheat UI / Translator 增强版）、文件一致性与更新提示；通过 `install_rpgmaker_tools.py` 的 `install-cheat` / `uninstall-cheat` 安装、升级、卸载，支持 dry-run；升级/修复时可 `--force` 并保留 `cheat.bak-telegames/` 备份，卸载只移除 Cheat UI 不影响 Hendrix/CSV/plugins.js
  - 存档编辑：支持 MV `.rpgsave`（LZString Base64）与 MZ `.rmmzsave`（pako zlib + Node UTF-8 落盘格式，并兼容原始 zlib），可修改**金钱、道具、武器、防具、开关、变量**；物品/开关/变量名称从游戏 `data/*.json` 读取
  - 写入前自动备份到 `save/_translator_backups/`，临时文件原子替换；支持选择备份恢复（恢复前也会先备份当前存档）；只列出 `file*.rpgsave/.rmmzsave`，不修改 `config`/`global` 存档
  - **Unity 离线存档数值编辑（unity-mono / unity-il2cpp）**：读取 `*_Data/app.info` 的公司/产品名，扫描 Proton `compatdata/*/pfx/.../AppData/LocalLow/<公司>/<产品>/` 与原生 Unity 用户目录中的 `*.es3`；支持严格 JSON 与 Easy Save 3 非标准内联类型（`"__type" : "float"40` 等）的数值字段读取/定点替换，保留原文件缩进、换行和类型；只允许修改 int/float 数值节点，写前自动备份到存档同目录 `_translator_backups/`，支持恢复并先创建安全备份；不重新序列化整个文件，因此不会改动字符串/布尔/未知结构
  - 限制：Cheat UI 增强版与上述 RPG Maker 存档编辑器仅支持 RPG Maker MV/MZ；Unity 数值编辑当前仅支持 `.es3` 明文数值，ForestWorld 等带校验/嵌套 JSON 字符串的文件与 Windows 注册表 PlayerPrefs 暂不支持；编辑存档前需关闭游戏；原始 JSON 编辑不做字段级校验，可能破坏游戏逻辑
- **资源一键提取（CG/音频/视频）**：`backend/media/` 核心库，两种入口共用同一实现，自动识别引擎：
  - **工作台**：项目行「资源」按钮 → 勾选类别/输出目录（Unity 项目另可选音频/图片转码格式）→ 后台任务 + 实时进度条 + 可取消（`/media/extract|status|stop`）→ 完成通知带分类汇总
  - **CLI**：`scripts/media_extract.py`，适合批处理/无 UI 场景
  - RMMV：`www/{img,audio,movies}`，加密文件（`.rpgmvp/.png_` 等）用 System.json 的 encryptionKey 解密，按 magic 还原真实扩展名
  - PGMMV：`Resources/{img,audio,movies}` 逐文件 Twofish 解密（复用 engines.pgmmv.crypto），明文透传
  - Unity：AssetStudioMod `-m export` 导出 Texture2D/Sprite/AudioClip/VideoClip（**Mono 与 IL2CPP 均可**，资源与脚本后端无关）；音频默认转 wav、图片默认转 png；取消时中止子进程并保留已导出文件

```sh
uv run python scripts/media_extract.py <游戏目录>                        # 默认全类别，输出 <游戏目录>_media
uv run python scripts/media_extract.py <游戏目录> -o <输出> --kinds cg,audio
```

## API 速查

| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST | `/api/projects` | 列表（含进度统计）/ 创建（自动识别引擎） |
| GET / DELETE | `/api/projects/{id}` | 详情 / 删除（级联删条目） |
| POST | `/api/projects/{id}/extract` | 提取入库（增量合并，保留译文） |
| POST | `/api/projects/{id}/inject` | 回填 `{mode: "patch" 或 "game", out_dir?, options?}`（Unity options: formats/font_ttf/font_names/lang） |
| GET | `/api/projects/{id}/export?format=` | 导出：`json` / `csv` / `mtool`（原文→译文 JSON） |
| GET | `/api/projects/{id}/entries` | 分页筛选 `kind/file/status/q/page/size` |
| GET | `/api/projects/{id}/stats` | 状态/种类/字符数统计 |
| GET | `/api/projects/{id}/filters` | kind/file 候选值 |
| PATCH | `/api/entries/{id}` | 改译文/状态（人工译文自动入 TM） |
| POST | `/api/entries/bulk-status` | 批量标记状态 |
| POST | `/api/projects/{id}/translate` | 启动批量机翻 `{ids? / only_untranslated / include_mt / provider?}` |
| GET / POST | `/api/projects/{id}/translate/status|stop` | 进度轮询 / 停止 |
| POST | `/api/projects/{id}/media/extract` | 启动资源提取后台任务 `{kinds, out_dir?, audio_format?, image_format?}` |
| GET / POST | `/api/projects/{id}/media/status|stop` | 进度轮询（stage/done/total/report）/ 取消 |
| CRUD | `/api/glossary` | 术语表（project_id=0 为全局） |
| POST | `/api/glossary/import/preview` | 导入预检：返回统计与冲突清单（不写库） |
| POST | `/api/glossary/import` | 批量导入（multipart：file + project_id + resolutions 裁决；未裁决冲突跳过） |
| GET | `/api/fs/list?path=` | 目录浏览（path 空 = 盘符列表；子目录带游戏识别标记） |
| GET / PUT | `/api/settings` | 设置读写（保存时同步 `config.json`；含 `skip_kinds` 机翻跳过分类） |
| POST | `/api/settings/test` | LLM 连通性测试 |
| POST | `/api/settings/test-fallback` | 测试免费降级接口（不保存设置） |
| GET | `/api/projects/{id}/runtime/status` | RPG Maker 运行时/Hendrix 状态 |
| GET | `/api/projects/{id}/cheat/status` | Translator Cheat UI 增强版状态/版本/源包信息 |
| POST | `/api/projects/{id}/cheat/install` | 安装/升级 Translator Cheat UI 增强版 `{dry_run, force}` |
| POST | `/api/projects/{id}/cheat/uninstall` | 仅卸载 Cheat UI `{dry_run, force}` |
| GET | `/api/projects/{id}/cheat/saves` | 列出 MV/MZ 存档槽位与摘要 |
| GET / PUT | `/api/projects/{id}/cheat/saves/{slot}` | 读取/修改存档（金钱/道具/武器/防具/开关/变量） |
| POST | `/api/projects/{id}/cheat/saves/{slot}/restore` | 恢复指定或最近备份 `{backup?}` |
| POST | `/api/projects/{id}/runtime/sync-csv` | 合并译文并写入 `game_messages.csv` |
| POST | `/api/projects/{id}/runtime/install|check|uninstall` | 调用本地 RPG Maker 工具安装器 |
| GET | `/api/inventory?root=` | 扫描游戏目录并识别汉化状态 |
| GET | `/api/projects/{id}/import/candidates` | 列出游戏目录内已有翻译文件 |
| POST | `/api/projects/{id}/import/preview` / `preview-upload` | 预览 MTool JSON / CSV / TSV 导入 |
| POST | `/api/projects/{id}/import/apply` / `apply-upload` | 导入项目条目和/或合并游戏 CSV |
| GET | `/api/projects/{id}/names` | 扫描说话人名字及缺失译文 |
| POST | `/api/projects/{id}/names/apply` | 合并说话人名字译文到 CSV |
| GET | `/api/projects/{id}/runtime/coverage?limit=&format=` | CSV 精确/片段覆盖率统计；`format=csv` 导出未覆盖清单 |

## 扩展新引擎

1. 新建 `backend/engines/<name>/`，实现 `EngineAdapter` 三个方法（参照 `rpgmaker/mv_mz.py`）：
   - `detect(game_dir)` → 引擎 id 或 None
   - `extract(game_dir)` → `(entries, meta)`，条目契约 `{kind, file, json_path, context, source}`
   - `inject(game_dir, entries, out_dir, mode)` → 回填结果
2. 在 `engines/__init__.py` 的 `ADAPTERS` 注册

前端**零改动**：工作台按 kind/file/json_path 通用操作，与引擎无关。

## 新增翻译提供商

- OpenAI 兼容（`/chat/completions`）：设置页改 Base URL 即可，无需代码
- 非兼容接口（DeepL/百度云等）：在 `backend/translate/` 新建类实现 `translate_batch(items, glossary) -> {id: 译文}`，在 `api/translate.py` 接入

## 测试

测试位于 `tests/`，全部是独立脚本（不用 pytest）：`uv run python tests/test_e2e.py`。每个 API 测试都会拉起隔离后端 + mock LLM，无需真实 API key。如果 shell 里设了 HTTP(S)/SOCKS 代理，跑测试前请先 unset——httpx 会继承 `ALL_PROXY`，在没装 `socksio` 时连 `127.0.0.1` 都会报错。真实游戏冒烟通过 `GT_TEST_*` 环境变量开启（见 `tests/README.md`），未设置时自动跳过。`tests/js/` 下的 JS 逻辑套件由 `node`（22+）执行，缺少 node 时自动跳过。覆盖范围：

- **E2E 12 步**（自动拉起隔离后端实例 + 模拟 LLM，无需真实 API key）：设置连通 → 建项目/引擎识别 → 提取 → 筛选 → 人工翻译 → 术语表 → 批量机翻（并发）→ 统计/CSV → 回填 → 内容逐项验证（指令链扩展、索引位移、紧凑格式）→ 补丁回读 → 翻译记忆命中
- **引擎集成**：PGMMV 解密/回填/letterLayout 扩充；Unity AutoTranslator 缓存格式/等长补丁/字体替换全链路、IL2CPP DummyDll 编排与缓存；Tyrano asar 读写/重打包；Godot PCK 解析/流式重打包/`.ks`+JSON 提取回填；资源提取三引擎（含真实游戏条件冒烟，未设置环境变量时自动跳过）
- **作弊**：Cheat UI 增强版状态/安装/dry-run/强制升级/卸载隔离；回想/事件扫描、单个执行与当前地图批量满足条件/去重快照恢复/已解锁未解锁筛选；存档备份/自动备份/恢复/清理；ValueLocks 角色敌人全数值锁与持久化；数据库结构化扩展与原始 JSON override；MV/MZ 与 Unity ES3 离线存档读取/编辑/备份/恢复
- **产品化**：本地 API token 鉴权/Host 校验（token 仅请求头）、API Key 密钥存储（默认 0600 `secrets.json`，仅在自行安装 `keyring` 后才走系统密钥链）/fallback 迁移与 config 脱敏、诊断包导出与日志脱敏、首次启动/外部工具检测、回填预览沙箱复用/验证/自动备份/清理/强制确认回滚、多引擎回填测试、跨引擎 QA 规则配置与缓存、项目流程概览/下一步建议、统一后台任务进度与取消、上下文与术语/TM建议、查找替换预览、翻译估算/失败重试、界面中/英/日切换、发布打包脚本
- **API**：目录浏览、MTool 导出、术语批量导入冲突裁决、设置持久化、资源提取后台任务

## 依赖管理（uv）

```sh
uv sync --all-groups                     # 安装/更新全部依赖（含 dev 组）
uv add <pkg>                             # 新增依赖（勿手改 pyproject 的依赖段）
uv add --group dev <pkg>                 # 新增开发工具
uv run <cmd>                             # 在 .venv 中运行任意命令，无需手动激活
```

（ruff / ty 的用法见开头「代码质量工具」）

## 已知边界

- Tyrano：v1 不提取宏参数内文本（如带 text 参数的标签）；`[iscript]/[html]` 代码块、`scenario/old/` 备份、`_preview` 稿、纯标点噪声行自动排除；asar 重打包为流式顺序拷贝（1GB 包约数十秒）；个别发行版若启用 asar 完整性校验导致重打包版启动失败，改用回填对话框的「解包覆盖目录」布局（app 目录优先于 asar 加载）

- 提取范围与局限见 `tools/01-RPGMaker/scripts/README.md`（移动路线内嵌脚本、357 嵌套参数等）
- PGMMV：图片内嵌文字不在文本回填范围（需另行修图替换 Resources/img）；letterLayout 扩充后建议实机验证字体图集渲染；`pgmdec` 依赖为 win_amd64/py3.11 平台 wheel，其他平台需按 `backend/engines/pgmmv/crypto.py` 提示自行安装
- Unity：IL2CPP 静态提取需配置 Il2CppDumper（未配置时提示走运行时路线）；metadata 版本过新/加密或 Dumper 失败时可换 Cpp2IL / AtiDev17 分支；大型游戏提取需 AssetStudioMod 全量加载（2.7GB ≈ 2~4 分钟，提取请求会阻塞等待）；等长静态补丁只覆盖字节等长的译文，不等长文本走 AutoTranslator 运行时方案或 UABEA 手工；**AutoTranslator 要求游戏路径全 ASCII**（含中文/日文路径时 Mono 的 HarmonyX 钩子全部失败，BepInEx#318）；MTool 不支持 Unity，已移除相关产物
- Godot：仅支持未加密/未压缩的 PCK v4 与 Tyrano `.ks`/JSON 标题；加密 PCK、`.gdc`/`.scn` 反编译不在内置范围（可借助 GodotPCKExplorer / GDRE Tools）；重打包为流式整包拷贝（1GB 级约数十秒）；PCK 加载效果需在 Windows/Proton 实机启动确认
- 作弊：目前仅支持 RPG Maker MV/MZ 本地单人游戏；内置增强版包含上游 Cheat UI v1.14.1（MIT，保留许可与上游说明）；游戏内存档备份仅支持 NW.js 桌面版；原始 JSON 编辑不做字段校验，可能破坏游戏逻辑；存档编辑仅覆盖金钱/道具/武器/防具/开关/变量，编辑前必须关闭游戏
- 资源提取：Unity 大型游戏首次导出耗时数分钟且占磁盘（DAINSLAVE 视频 2.7GB 级；有缓存后 CG 提取实测 <5s），任务在后台线程执行、可随时取消；Sprite 与 Texture2D 有图集重复，只要立绘/背景时可后续加过滤；任务状态存内存，重启后端后进行中任务丢失（产物文件保留）
- 机翻返回数量与输入不符时整批记为失败（可调小 batch_size 或在界面重试）
- 单用户本地工具：仅监听 `127.0.0.1`，并用每次启动随机生成的 API token 守护接口；这是防止本机其他程序误访问，**不是**多用户安全加固。不要把它放到反向代理之后，也不要改绑局域网地址。
- 跨平台：PGMMV 加密资源依赖 `vendor/` 中的 x86_64 轮子（CPython 3.11），其他架构需从源码编译 `pgmdec`；Unity AutoTranslator 运行时补丁仍仅支持 Windows。
- 免费降级接口是非官方端点，可能变更或限流：MyMemory 有匿名日额度，Google 在部分网络不可达。降级译文按行翻译、不注入术语表，且文本会发送到第三方公开接口；不接受时可在设置中关闭。
- Hendrix 运行时汉化依赖**付费商业插件**（Sang Hendrix）。应用只调用本机安装器/插件路径，绝不提交或分发插件；写入 CSV 时默认合并并保留游戏里已有的行。

## 本仓库**不包含**什么

这是一个**工具**，不是汉化补丁包，仓库里没有任何受版权保护的游戏内容：

- **不含游戏数据**——没有 ROM、游戏压缩包、`.rpgsave` 存档、解包素材或项目数据库；`data/`、`config.json`、`secrets.json` 均按设计被 git 忽略。
- **不含付费或不可再分发的插件**——Hendrix（Sang Hendrix）是付费商业插件，应用只调用你本机的路径，切勿提交或分发。
- **第三方工具只列下载来源，不放二进制**——AssetStudioMod、Il2CppDumper、GodotPCKExplorer、GDRE Tools 需自行从上游获取。
- **已随仓库保留的署名**——内置的增强版作弊层是 Cheat UI v1.14.1 的 MIT 分支（`backend/cheat/bundled/`，含 `UPSTREAM.md` 与 `LICENSE-CheatUI.txt`），`vendor/` 内是带 sha256 记录的 MIT 许可 `pgmdec` 轮子；再分发时请保留这些声明。这些组件仍按各自上游许可发布，本项目的 BUSL-1.1 不覆盖它们（详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)）。

对你没有权利处理的游戏进行汉化、或分发解包得到的受版权素材，责任自负。请用于自己购买的游戏，或个人学习/已获授权的同人翻译。

## 许可证

[Business Source License 1.1](LICENSE)——简而言之：

- **个人与非营利汉化永久免费。** 你可以阅读、运行、修改、再分发代码，也可以用它为自己的翻译项目或非营利工作服务。
- **拿去收费需要授权。** 出售本软件或其衍生版本，或把它作为付费托管/嵌入服务提供给他人，都需要商业授权——请联系 `2098415680@qq.com`。
- **每个版本在发布满两年后自动转为 GPL-3.0。** Change Date 按版本分别计算，所以已有授权不会被收回，只是到期变自由。
- **0.1.0 与 0.2.0 曾以 MIT 发布**，对已经拿到那份副本的人而言授权不可撤回；BUSL-1.1 自 0.3.0 起生效。
- **第三方组件不受影响**——Cheat UI、`pgmdec` 轮子、Vue/Vuetify/Axios 与内置字体仍是 MIT/Apache 许可，清单见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

关于贡献：提交 PR 即表示你授权维护者对该贡献再许可（包括商用授权）。没有这一条，今天开放的项目将来也无法增设商业授权线。
