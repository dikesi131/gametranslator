<template>
  <div class="help-page">
    <div class="page-head">
      <h2>帮助手册</h2>
      <span class="muted small">游戏汉化新手指南：从建项目到运行汉化版游戏的完整流程</span>
    </div>

    <!-- 目录 -->
    <el-card shadow="never" class="toc-card">
      <div class="toc">
        <el-button v-for="s in sections" :key="s.id" text size="small" @click="scrollTo(s.id)">
          {{ s.title }}
        </el-button>
      </div>
    </el-card>

    <!-- 1 汉化流程总览 -->
    <el-card shadow="never" id="sec-flow" class="sec">
      <template #header>一、游戏汉化是怎么完成的</template>
      <p>
        把一款外文游戏变成中文版，本质是「<b>把游戏里的文字取出来 → 翻译成中文 → 再放回游戏里</b>」。
        不同引擎的游戏，文字存放的位置和格式不同，所以每一步都要用对应引擎的方法处理。完整流程：
      </p>
      <el-steps :active="5" align-center finish-status="success" class="flow-steps">
        <el-step title="① 识别引擎" description="确认游戏是 RPG Maker / PGMMV / Unity 等哪种引擎制作" />
        <el-step title="② 提取文本" description="从游戏文件中解析出所有可翻译文字，导入工作台" />
        <el-step title="③ 翻译校对" description="机器翻译打底，人工逐条校对润色（可配术语表统一专有名词）" />
        <el-step title="④ 回填打包" description="把译文写回游戏数据，生成补丁文件" />
        <el-step title="⑤ 测试运行" description="把补丁覆盖到游戏目录，启动游戏验证效果" />
      </el-steps>
      <el-alert type="info" :closable="false" style="margin-top: 12px"
                title="本工作台把 ②③④ 做成了一站式操作；① 在建项目时自动完成；⑤ 按「六、回填与运行汉化版游戏」的说明操作即可。" />
    </el-card>

    <!-- 2 快速上手 -->
    <el-card shadow="never" id="sec-quickstart" class="sec">
      <template #header>二、快速上手（第一次使用按这个顺序做）</template>
      <ol class="steps-list">
        <li>
          <b>先扫描游戏库</b>：打开左侧「游戏库」，输入目录（如 <code>~/telegames</code>）扫描，
          确认游戏是否已内置中文、已打中文补丁或已有 <code>翻译文件.json</code> / <code>game_messages.csv</code>；
          已有翻译可在项目页「导入」直接复用，避免重复翻译。
        </li>
        <li>
          <b>配置翻译接口</b>：打开左侧「设置」，填写 LLM 的 Base URL、API Key、模型名
          （任何 OpenAI 兼容接口都可以，如 DeepSeek、通义千问、OpenAI、本地 Ollama 等），
          源语言选「日语」（或游戏实际语言），目标语言「简体中文」，点「测试连通性」确认变绿后保存。
          没有 LLM 也可以开启「翻译降级」，直接用无需 API key 的免费接口机翻。
        </li>
        <li>
          <b>新建项目</b>：「游戏项目」页 → 右上角「新建项目」→ 点「浏览」选中<b>游戏根目录</b>
          （就是游戏 exe 所在的文件夹，不是存档目录）→ 创建。系统会自动识别引擎，识别失败会提示原因。
        </li>
        <li>
          <b>提取文本</b>:创建后自动开始提取；以后也可以随时点项目行的「提取」重新提取
          （增量合并，已翻好的译文不会丢）。提取完成后进度列会显示条目总数。
        </li>
        <li>
          <b>批量机翻</b>：点「工作台」进入项目 → 右上角「机翻全部未翻译」。系统会跳过
          代码/插件指令等非玩家可见文本（设置页可调整跳过范围），翻译记忆命中的句子直接复用、不耗额度。
          LLM 失败或拒译时会自动降级到免费接口（Bing / MyMemory / Google，可在设置中关闭）。
        </li>
        <li>
          <b>人工校对</b>：在译文列逐条修改机翻结果，用快捷键提效（见下一节）。
          专有名词先在「术语表」里约定好统一译法，机翻时会自动遵守。
        </li>
        <li>
          <b>回填</b>：校对到满意后，回「游戏项目」页点「回填」，选择输出方式（详见第六节），
          得到汉化补丁。RPG Maker MV/MZ 还可以用「运行时」面板生成/合并
          <code>game_messages.csv</code>，配合本机已有的 Hendrix 插件做运行时汉化。
        </li>
      </ol>
    </el-card>

    <!-- 3 工作台 -->
    <el-card shadow="never" id="sec-workbench" class="sec">
      <template #header>三、工作台操作与快捷键</template>
      <h4>条目状态流转</h4>
      <p>
        每条文本有四种状态：<el-tag size="small">未翻</el-tag> →
        <el-tag size="small" type="warning">机翻</el-tag>（机器翻译完成，等待校对）→
        <el-tag size="small" type="success">已校对</el-tag>；人工直接翻译的条目用
        <el-tag size="small" type="info">已翻</el-tag>。
        状态可以手动下拉修改，也可以勾选多条后「标记选中」批量改。
      </p>
      <h4>快捷键（校对效率核心）</h4>
      <el-table :data="shortcuts" border size="small" style="max-width: 640px">
        <el-table-column prop="keys" label="快捷键" width="160">
          <template #default="{ row }"><code class="kbd">{{ row.keys }}</code></template>
        </el-table-column>
        <el-table-column prop="desc" label="作用" />
      </el-table>
      <h4>其他要点</h4>
      <ul>
        <li><b>自动保存</b>：译文输入框失去焦点即保存，无需手动点保存按钮。</li>
        <li><b>筛选</b>：顶部可按 kind（文本类别）、文件、状态筛选，或全文搜索原文/译文。
          校对时常用「状态=机翻」只看需要人工处理的条目。</li>
        <li><b>推荐校对节奏</b>：状态筛「机翻」→ 逐条修改 → <code class="kbd">Ctrl+Enter</code> 标记已校对并自动跳下一条
          → 一页翻完自动进入下一页，中途随时可停（进度已保存）。</li>
      </ul>
    </el-card>

    <!-- 4 术语表与翻译记忆 -->
    <el-card shadow="never" id="sec-glossary" class="sec">
      <template #header>四、术语表与翻译记忆</template>
      <ul>
        <li><b>术语表</b>：约定专有名词的统一译法（人名、地名、技能名……）。分「全局」（所有项目生效）
          与「项目」两级，项目级优先。支持 CSV / JSON 批量导入；导入时若同一术语已有不同译文，
          系统会列出冲突让你逐条裁决（保留旧的 / 用新的 / 跳过），不会静默覆盖。</li>
        <li><b>翻译记忆（TM）</b>：所有翻译过并保存的句子自动沉淀，跨项目全局共享。
          下次遇到完全相同的原文（如「是」「否」「返回标题」这类高频句）直接秒翻，不消耗模型额度。</li>
        <li>机翻时术语表会随请求发给模型作为翻译约束，因此<b>建议在批量机翻之前先把主要术语录入</b>。</li>
      </ul>
    </el-card>

    <!-- 5 资源提取 -->
    <el-card shadow="never" id="sec-media" class="sec">
      <template #header>五、提取游戏资源（CG / 音频 / 视频）</template>
      <p>
        「游戏项目」页每行的「资源」按钮可一键导出游戏内嵌的图片、音频、视频，三种引擎通用，
        加密资源自动解密（RPG Maker 的 .rpgmvp 等、PGMMV 的 Twofish 加密、Unity 的压缩纹理转码）。
      </p>
      <ul>
        <li><b>用途</b>：CG 导出后可以修图替换图内文字（图片里的字无法通过文本回填汉化）；
          音频用于配音替换；视频用于制作外挂/内嵌字幕。</li>
        <li><b>输出</b>：按 <code>cg / audio / video</code> 三个子目录存放，默认输出到游戏目录同级的
          <code>media</code> 文件夹，可自定义。</li>
        <li>提取在后台执行，可关闭窗口后再回来查看；Unity 大型游戏（数 GB）首次导出需要几分钟，可随时取消。</li>
        <li>同类功能也有命令行版：<code>translator/scripts/media_extract.py</code>，适合批量处理。</li>
      </ul>
    </el-card>

    <!-- 6 回填与运行 -->
    <el-card shadow="never" id="sec-inject" class="sec">
      <template #header>六、回填译文与运行汉化版游戏</template>

      <h4>6.1 回填的两种模式（所有引擎通用）</h4>
      <ul>
        <li><b>生成补丁目录（推荐）</b>：只把发生修改的文件写到输出目录，保持与游戏相同的相对路径结构。
          <b>游戏原文件完全不动</b>，随时可还原。</li>
        <li><b>直接覆盖游戏目录</b>：原地修改游戏文件。仅当你已有完整原版备份时使用。</li>
      </ul>
      <el-alert type="warning" :closable="false"
                title="运行汉化版的通用方法：把补丁输出目录里的所有文件，按原目录结构复制覆盖到游戏根目录，然后正常启动游戏 exe 即可。想还原原版时，用备份（约定放在 games/<游戏>/original/）覆盖回去。" />

      <h4>6.2 RPG Maker MV / MZ</h4>
      <p>
        回填产物是修改后的 <code>data/*.json</code>（地图、 common events、系统文本等）。
      </p>
      <ol class="steps-list">
        <li>回填（补丁模式）→ 得到输出目录，内含 <code>data/</code> 子目录。</li>
        <li>把输出目录里的 <code>data</code> 文件夹整个复制到游戏的 <code>www/</code>（或直接是游戏根目录）下，选择「替换/合并」。</li>
        <li>启动游戏即为中文版。无需安装任何插件或运行库。</li>
      </ol>

      <h4>6.3 Pixel Game Maker MV（PGMMV）</h4>
      <p>
        回填产物是明文 <code>project.json</code>（游戏引擎按文件头自动识别明文/加密，无需重新加密），
        同时已自动扩充 letterLayout 字体字符集（否则中文会显示成方块）。
      </p>
      <ol class="steps-list">
        <li>回填 → 把产物 <code>project.json</code> 复制覆盖游戏的 <code>Resources/data/project.json</code>。</li>
        <li>启动游戏。若个别中文缺字形，说明该字不在扩充字符集内，反馈补充即可。</li>
      </ol>

      <h4>6.4 Unity（Mono / IL2CPP）—— 四种回填策略</h4>
      <p>Unity 游戏结构复杂，回填对话框中可勾选一种或多种策略组合使用：</p>
      <el-table :data="unityStrategies" border size="small">
        <el-table-column prop="name" label="策略" width="150" />
        <el-table-column prop="what" label="产物与原理" min-width="240" />
        <el-table-column prop="how" label="怎么让游戏生效" min-width="260" />
      </el-table>
      <h4>6.4.1 AutoTranslator 方案部署步骤（勾选了「AutoTranslator 缓存」时）</h4>
      <p class="muted small">
        下载（GitHub 官方 Releases）：
        <a href="https://github.com/BepInEx/BepInEx/releases/latest" target="_blank">BepInEx 5.x</a>
        （64 位游戏选 <code>BepInEx_win_x64_*.zip</code>，32 位选 <code>BepInEx_win_x86_*.zip</code>；
        游戏根目录有 <code>UnityCrashHandler64.exe</code> 即 64 位、<code>UnityCrashHandler32.exe</code> 即 32 位）；
        <a href="https://github.com/bbepis/XUnity.AutoTranslator/releases/latest" target="_blank">XUnity.AutoTranslator</a>
        选 <code>XUnity.AutoTranslator-BepInEx-*.zip</code>（Mono 游戏用不带 IL2CPP 后缀的包）。
      </p>
      <ol class="steps-list">
        <li>解压 BepInEx zip <b>全部内容</b>到游戏根目录（游戏 exe 所在目录）。</li>
        <li>解压 XUnity.AutoTranslator zip 到游戏根目录（合并进 BepInEx/，增加 plugins 与 Translation 目录）。</li>
        <li>把回填产物里的 <code>BepInEx/Translation/</code> 目录整体复制进游戏的 <code>BepInEx/</code>（合并）。</li>
        <li>启动一次游戏后退出 —— 生成 <code>BepInEx/config/AutoTranslatorConfig.ini</code>。</li>
        <li>编辑该配置：<code>Language=zh-CN</code>（必须与补丁 Translation/ 下的目录名一致）；
          <code>FromLanguage=ja</code>（游戏原语言）；<code>Service</code> 留空即纯离线缓存翻译、不联网。</li>
        <li>同配置设置 <code>FallbackFontTextMeshPro=Microsoft YaHei</code>（或任何已安装的系统中文字体名）：
          游戏字体缺译文 glyphs 时（……、～ 或简体字显示方框 □），AutoTranslator 会以该字体作 TMP 回退字体
          在运行时自动补字，<b>无需修改游戏资产</b>，是解决实时翻译缺字方框的官方推荐方案。</li>
        <li>再次启动游戏，文本实时替换生效；异常时看 <code>BepInEx/LogOutput.log</code>。</li>
      </ol>
      <p class="muted small" style="margin-top: 8px">
        回填完成后输出目录里会生成「安装说明.txt」，把上述步骤按你的实际勾选整理好了，照着做即可。
        推荐组合：<b>等长静态补丁 + 字体替换</b>（免插件、开箱即用），不等长的文本再用 AutoTranslator 兜底。
      </p>
      <el-alert type="warning" :closable="false" style="margin-top: 8px"
                title="游戏安装路径必须全 ASCII（不含中文/日文等双字节字符）：否则因 Mono 已知缺陷（BepInEx#318），AutoTranslator 的所有文本钩子会安装失败、翻译不生效（症状：游戏仍是原文，BepInEx/LogOutput.log 中大量 HarmonyX patch 失败报错）。路径含双字节字符时，先把游戏整体移动到 ASCII 路径（如 D:\Games\XXX）再安装补丁。" />
      <el-alert type="info" :closable="false" style="margin-top: 8px"
                title="IL2CPP 后端的 Unity 游戏：在「设置 → 引擎工具」配置 Il2CppDumper（可执行文件或 .dll + dotnet）后，提取时会先生成 DummyDll 再交给 AssetStudioMod，后续翻译与回填流程同 Mono；未配置时仍可使用 BepInEx 6 IL2CPP + XUnity.AutoTranslator 运行时方案。" />

      <h4>6.5 TyranoScript</h4>
      <p>
        回填按游戏数据布局自动分两种：<b>散目录</b>（数据已解包在目录中）输出译后的 <code>.ks</code>
        剧本文件（保持相对路径），复制覆盖进游戏对应目录即可；
        <b>asar 包</b>（数据在 <code>resources/app.asar</code> 内）在回填对话框二选一：
      </p>
      <ul>
        <li><b>重打包 app.asar</b>（默认）：生成单个 app.asar 补丁，备份原包后替换之；</li>
        <li><b>解包覆盖目录</b>：全解包为带译文的 <code>app/</code> 目录，放入游戏
          <code>resources/</code> 下即优先于 asar 加载（可绕开个别发行版的 asar 完整性校验），删除该目录即还原。</li>
      </ul>
      <p class="muted small">
        Tyrano 为 HTML 渲染，<b>无字体缺字问题</b>；文本按 <code>data/scenario/*.ks</code> 逐行提取
        （对白行与 #说话人行），行内 [l]/[p]/[r] 等控制标签回填时自动原位保留；作者备份目录（scenario/old/）
        与 _preview 预览稿自动排除。
      </p>

      <h4>6.6 Godot（PCK 内含 Tyrano .ks / JSON）</h4>
      <p>
        工作台支持未加密的 Godot 4 <code>*.pck</code>：提取其中的 TyranoScript 剧本
        <code>tyrano/data/scenario/**/*.ks</code>（kind=<code>tyrano_text</code> / <code>tyrano_name</code>）
        及章节/回想 JSON 的 <code>title</code>/<code>name</code> 字段（kind=<code>godot_json</code>）。
      </p>
      <ol class="steps-list">
        <li>回填（补丁模式）→ 输出目录生成新的 <code>*.pck</code> 与「安装说明.txt」，覆盖游戏根目录同名 PCK 即可。</li>
        <li>直接覆盖模式会原位重打包 PCK，并先备份为 <code>*.pck.bak-telegames</code>。</li>
        <li>重打包只改写译文涉及的 .ks/JSON，其余资源按原始字节流式拷贝；PCK 内其他文件不改动。</li>
      </ol>
      <p class="muted small">
        仅支持未加密、未压缩的 GDPC/PCK v4；遇到加密 PCK 会提示不支持，可先用 GodotPCKExplorer
        或 GDRE Tools 解密/解包。Godot 游戏在 Linux 上可用 Proton 运行，重打包后的 PCK 建议实机启动确认。
      </p>

      <h4>6.7 关于 MTool（注意：不支持 Unity）</h4>
      <p>
        MTool 开发者已明确表示<b>不支持 Unity 引擎</b>，因此工作台对 Unity 项目不提供 MTool 产物，
        项目行「导出 → MTool 格式」也仅对非 Unity 项目显示（供 MTool 自身支持的引擎使用，以 MTool 官方说明为准）。
        Unity 游戏的运行时翻译请走 6.4 的 AutoTranslator 方案，免插件方案用等长静态补丁 + 字体替换。
      </p>

      <h4>6.8 作弊与存档编辑（RPG Maker MV/MZ）</h4>
      <p>
        RPG Maker 项目的「作弊」按钮打开作弊对话框，分为两个页签：
      </p>
      <ul>
        <li><b>Translator Cheat UI 增强版</b>：默认使用内置增强包（基于 MIT 许可的 Cheat UI v1.14.1，单目录 <code>cheat/</code>、单 <code>main.js</code> loader，避免两套面板冲突）；
          检测已安装状态（未安装 / 上游 Cheat UI / 增强版）、文件一致性与更新提示，支持安装、升级为增强版、修复、卸载、dry-run；
          旧 <code>cheat/</code> 备份为 <code>cheat.bak-telegames/</code>；卸载不影响 Hendrix/CSV。设置中的 Cheat UI 源包仅作高级外部覆盖。</li>
        <li><b>游戏内增强面板</b>：
          <ul>
            <li><b>回想 / 事件助手</b>：扫描地图全部事件（含未满足条件的隐藏事件），查看条件与命令摘要、关键词/跨地图识别；
              可按「全部事件 / 全部疑似回想 / 已解锁回想 / 未解锁回想」筛选，显示已解锁/未解锁与未满足条件数；
              支持「一键满足当前地图疑似回想条件」（合并去重快照，可一次恢复，不执行事件）；
              由用户逐个选择「播放此事件页」「满足出现条件」「传送到事件旁」「查看事件分析」「执行关联公共事件」，可恢复助手修改的条件快照；不做批量播放。</li>
            <li><b>存档备份 / 自动备份</b>：手动快照、存档后/定时自动备份、保留份数清理、整包/单文件恢复，恢复前自动再备份（桌面 NW.js 可用）。</li>
            <li><b>数值锁定</b>：除原有金币/物品/开关变量/状态/计时器外，可锁角色/敌人的 HP/MP/TP、角色等级/EXP 与 8 项能力值，集中管理。</li>
            <li><b>扩展数据库 / 原始 JSON 编辑器</b>：结构化编辑角色/道具/武器/防具/状态/公共事件基础字段；
              原始 JSON 可编辑 15+ 数据表的单条记录（含插件自定义字段）、校验、导入导出与重置；仅运行时覆盖并随存档保存，不改原游戏 data 文件。</li>
          </ul>
        </li>
        <li><b>存档编辑（translator）</b>：选择 <code>file*.rpgsave</code>（MV）或 <code>file*.rmmzsave</code>（MZ），修改金钱、道具、武器、防具、开关、变量。
          物品/开关/变量名称读取自游戏 <code>data/*.json</code>。每次保存前自动备份到 <code>save/_translator_backups/</code>，
          支持从备份恢复（恢复前会再次备份当前存档）。</li>
        <li><b>Unity 离线数值编辑</b>：Unity 项目的「作弊」按钮打开「存档数值编辑」页签；根据 <code>*_Data/app.info</code>
          扫描 Proton <code>compatdata</code> 的 <code>AppData/LocalLow/&lt;公司&gt;/&lt;产品&gt;</code> 与原生 Unity 目录中的
          <code>*.es3</code>（Easy Save 3 明文存档）。列出可编辑的 int/float 数值路径并定点替换，保留原文件格式；
          写前自动备份到存档同目录 <code>_translator_backups/</code>，支持恢复并自动创建安全备份。
          当前仅支持 <code>.es3</code> 数值字段；ForestWorld 等带校验/嵌套 JSON 的文件与 Windows 注册表 PlayerPrefs 暂不支持。</li>
      </ul>

      <h4>6.9 项目流程、QA、回填预览与安全</h4>
      <ul>
        <li><b>首次启动与密钥</b>：首次打开会显示设置向导并检测外部工具；API Key 存在系统密钥链（Windows/macOS，
          或 Linux 显式设置 <code>GT_SECRET_BACKEND=keyring</code>）或 0600 <code>secrets.json</code> 中，
          不写入 <code>config.json</code>。本地接口需要启动器生成的访问令牌（通过 URL hash 传入，不会进入访问日志/下载链接）；
          设置页可导出已脱敏的诊断包。</li>
        <li><b>项目流程概览</b>：工作台顶部显示提取 → 翻译 → 校对 → QA → 回填状态和推荐下一步；
          右上角「后台任务」统一显示提取/翻译/资源提取进度，可取消并查看错误。</li>
        <li><b>回填预览与回滚</b>：点击「预览变更」查看将被写入的文件及新增/修改/无变化/错误；
          直接覆盖游戏前会自动备份涉及文件，执行后进行验证，并可在「回填历史」一键回滚。
          补丁目录模式直接删除输出目录即可。</li>
        <li><b>跨引擎 QA</b>：检查译文与原文相同、残留假名、控制符/占位符不一致、术语表漏用、
          同原文多译法、译文异常增长、首尾空白异常和未翻译条目；支持筛选、定位条目与导出 CSV，
          可在设置中禁用单条规则并调整长度告警倍数。</li>
        <li><b>工作台增强</b>：条目「上下文」可查看前后文、术语表建议、TM/同原文译法并一键替换/追加；
          「查找替换」支持范围/字段/正则预览与数量校验；批量机翻前显示估算，失败任务可重试失败项；
          回填预览复用沙箱结果并以后台任务运行，历史备份按份数自动清理。</li>
      </ul>
      <el-alert type="warning" :closable="false" style="margin-top: 8px"
                title="编辑存档前请关闭游戏；原始 JSON 编辑不做字段校验可能破坏游戏逻辑；Cheat UI/回想/数据库编辑仅支持 RPG Maker MV/MZ，Unity 离线数值编辑仅支持 .es3 明文数值字段。" />
    </el-card>

    <!-- 7 FAQ -->
    <el-card shadow="never" id="sec-faq" class="sec">
      <template #header>七、常见问题</template>
      <el-collapse>
        <el-collapse-item v-for="f in faqs" :key="f.q" :title="f.q">
          <div v-html="f.a"></div>
        </el-collapse-item>
      </el-collapse>
    </el-card>

    <!-- 8 数据安全 -->
    <el-card shadow="never" id="sec-data" class="sec">
      <template #header>八、数据与隐私</template>
      <ul>
        <li>本工具<b>完全本地运行</b>，服务只监听 127.0.0.1，无任何账号与云端上传；
          外发请求只有两类：你自己配置的 LLM 翻译接口，以及可关闭的免费降级接口
          （Bing / MyMemory / Google，发送待翻译文本）。</li>
        <li>项目、译文、术语、翻译记忆都存在 <code>translator/data/translator.db</code>（SQLite 单文件），
          复制该文件即完整备份；删除即重置（设置会从 config.json 自动恢复）。</li>
        <li>API Key 保存在 <code>translator/config.json</code>，请勿把该文件发给他人或提交到代码仓库。</li>
        <li>补丁模式回填与资源提取都是<b>只读</b>操作，不会修改游戏原文件。</li>
      </ul>
    </el-card>
  </div>
</template>

<script setup>
const sections = [
  { id: 'sec-flow', title: '一、汉化流程总览' },
  { id: 'sec-quickstart', title: '二、快速上手' },
  { id: 'sec-workbench', title: '三、工作台与快捷键' },
  { id: 'sec-glossary', title: '四、术语表与翻译记忆' },
  { id: 'sec-media', title: '五、提取游戏资源' },
  { id: 'sec-inject', title: '六、回填与运行汉化版' },
  { id: 'sec-faq', title: '七、常见问题' },
  { id: 'sec-data', title: '八、数据与隐私' },
]

function scrollTo(id) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

const shortcuts = [
  { keys: 'Ctrl + Enter', desc: '保存当前译文并流转状态：未翻→已翻（需已输入译文）、机翻→已校对；已翻/已校对仅保存文本' },
  { keys: 'Ctrl + ↓', desc: '跳到下一条译文输入框（当前页末尾时自动翻到下一页首条；跳走时自动保存当前条目）' },
  { keys: 'Ctrl + ↑', desc: '跳到上一条译文输入框（当前页首条时自动翻到上一页末条）' },
]

const unityStrategies = [
  {
    name: 'AutoTranslator 缓存',
    what: '生成 BepInEx/Translation/<语言>/Text/_AutoGeneratedTranslations.txt，运行时由 XUnity.AutoTranslator 插件按「原文=译文」实时替换',
    how: '需要给游戏安装 BepInEx + XUnity.AutoTranslator 插件（解压到游戏根目录），并把插件配置里 Language 设为与回填时相同的语言目录名（如 zh-CN）；之后正常启动游戏',
  },
  {
    name: '等长静态补丁',
    what: '译文与原文 UTF-8 字节数相同时，直接改写游戏资产文件（level*/sharedassets* 等），零插件依赖；不等长的译文自动跳过（会提示条数）',
    how: '把输出目录里的 *_Data 下同名文件覆盖到游戏目录，直接启动游戏',
  },
  {
    name: '字体替换',
    what: '把游戏字体资产的数据替换为你指定的中文 TTF（解决中文字形缺失/豆腐块，TextMeshPro 动态字体即刻生效）',
    how: '随补丁一起覆盖对应 assets 文件即可；回填时需填写中文字体 TTF/OTF 路径（推荐思源黑体 SC / Noto Sans SC：OFL 授权可嵌入分发，且与多数 Unity 游戏原带的 NotoSansJP 同族、视觉一致；微软雅黑等系统字体许可禁止再分发，只宜作运行时回退字体）',
  },
]

const faqs = [
  {
    q: '回填后游戏里中文/标点显示成方框 □？',
    a: '游戏字体缺字形（实时翻译引入的字符原游戏从未显示过，最易触发）。Unity + AutoTranslator 路线：在 <code>BepInEx/config/AutoTranslatorConfig.ini</code> 设 <code>FallbackFontTextMeshPro=Microsoft YaHei</code>（运行时回退字体，自动补字，见 6.4.1）；免插件静态补丁路线：回填时勾选「字体替换」并指定全字形中文 TTF。排查方法：搜 <code>Player.log</code> 中 "not found in the"，可看到缺字码位与字体名。',
  },
  {
    q: '新建项目时提示「无法识别引擎」？',
    a: '请确认选择的是<b>游戏根目录</b>：RPG Maker MV/MZ 应有 <code>www/</code> 或 <code>data/System.json</code>；PGMMV 应有 <code>Resources/data/project.json</code>；Unity 应有 <code>UnityPlayer.dll</code> 和 <code>xxx_Data</code> 文件夹；TyranoScript 应有 <code>tyrano/</code> + <code>data/scenario</code> 或 <code>resources/app.asar</code>；Godot 应有 magic 为 <code>GDPC</code> 的 <code>*.pck</code>。其他引擎（吉里吉里、Ren\'Py、Unreal 等）暂未支持，可参考 wikis 目录的引擎指南手工处理。',
  },
  {
    q: '作弊功能支持哪些引擎？会不会改坏存档？',
    a: '目前仅支持 RPG Maker MV/MZ 项目。Cheat UI 通过本地源包安装/升级，修改前会备份原 <code>cheat/</code> 和 <code>main.js</code>；「存档编辑」只修改金钱、道具、武器、防具、开关、变量，写入前自动备份到 <code>save/_translator_backups/</code> 并支持恢复。编辑存档前必须先关闭游戏；Cheat UI 的「强制替换」和自定义插件修改存档格式仍建议自行保留完整备份。',
  },
  {
    q: '提取出来的条目比游戏实际文本少？',
    a: '工作台只提取「可定位、可安全回填」的文本。以下内容不在范围：图片内嵌文字（用「资源」按钮导出 CG 后修图）、视频烧录字幕、部分引擎写死在代码里的字符串。Unity IL2CPP 游戏需先在「设置 → 引擎工具」配置 Il2CppDumper 才能静态提取。',
  },
  {
    q: '批量机翻报错或一直失败？',
    a: '① 到「设置」点「测试连通性」检查 Base URL / API Key / 模型名；② 模型输出不稳定时把「批大小」调小（如 5）；③ 需要代理的环境请先给系统/终端配置代理后再启动服务。若开启了「翻译降级」，LLM 失败的条目会自动改用免费接口；可在设置里点「测试免费接口」确认哪家可用。失败的条目不会丢失，修复后可重新机翻（已翻过的会走翻译记忆，不重复扣额度）。',
  },
  {
    q: 'RPG Maker 的「运行时」和普通「回填」怎么选？',
    a: '普通回填直接修改 data/*.json，生成可分发补丁，适合大多数 MV/MZ 游戏。运行时汉化使用 Hendrix 插件读取 game_messages.csv，不改数据 JSON，适合插件会动态改写文本或想保留原数据的场景。Hendrix 是付费商业插件，只能使用自己购买的副本，不能随补丁分发；项目页「运行时」面板负责合并 CSV、安装/检查/卸载本机插件，写入前会备份。',
  },
  {
    q: '游戏已经有中文或翻译文件了怎么办？',
    a: '先在「游戏库」扫描：内置语言表（如 StreamingAssets/Lang/简体中文.txt）、BepInEx 中文补丁、Hendrix CSV、MTool 翻译文件都会被标记。MTool JSON / game_messages.csv / TSV 可在项目页「导入」预览并合并：精确匹配可写入项目条目，片段级翻译可合并到 game_messages.csv；MTool 的 MTool_Meta 元数据行会自动跳过。',
  },
  {
    q: 'Unity 游戏的 StreamingAssets/Lang 语言表怎么处理？',
    a: '若存在 `StreamingAssets/Lang/简体中文.txt` 等 `ID = text` 语言表，translator 会提取为 unity_lang 条目（日文原文来自上一行 # 注释或 セリフ集.txt）；回填时勾选「语言表写回（StreamingAssets）」即可只改 = 右侧并保留注释、分节、BOM 和换行。字体字符集（SDF/CharacterTable）等噪声会被自动过滤。',
  },
  {
    q: '运行时汉化怎么知道还有多少没翻？',
    a: '在项目页「运行时」面板点「覆盖率检查」，会统计精确匹配、Hendrix Partial Matching 片段命中与未覆盖条目（含假名数量），列出残留样例，并可「导出未覆盖 CSV」；补翻后再执行「写入/更新 CSV」。',
  },
  {
    q: '免费降级接口是什么？会额外收费吗？',
    a: '设置 →「翻译降级」默认开启，使用 Bing / MyMemory / Google 的免费网页接口，不需要 API key、不额外收费。它们是非官方端点，可能限流或失效；MyMemory 有匿名日额度，Google 在部分网络不可达。降级译文按行翻译、不注入术语表，且文本会发送到第三方公开接口；介意时可直接关闭，只使用 LLM。',
  },
  {
    q: '回填后游戏里中文显示成方块/豆腐字？',
    a: '字体缺中文字形。Unity 游戏请在回填时勾选「字体替换」并填写中文 TTF 路径；PGMMV 回填已自动扩充字体字符集，若仍缺字属于个例，提取反馈即可；RPG Maker MV/MZ 使用系统字体，一般不会缺字。',
  },
  {
    q: '想还原成原版游戏怎么办？',
    a: '补丁模式回填从不修改游戏原文件——把覆盖过去的补丁文件删掉或用原版备份覆盖回去即可。本项目约定每个游戏的原版完整保存在 <code>games/&lt;游戏名&gt;/original/</code>。',
  },
  {
    q: '服务怎么启动/停止？换了端口打不开页面？',
    a: '启动：<code>cd translator</code> 后 <code>uv run python run.py</code>（默认 http://127.0.0.1:8765，可用 --port 指定）。停止：关闭运行窗口或 Ctrl+C。页面数据都在后端数据库里，重启服务不会丢失。',
  },
  {
    q: '重新提取会不会覆盖我已翻好的译文？',
    a: '不会。重新提取是增量合并：按「文件 + 定位路径 + 类别」匹配，已有译文与状态原样保留，只更新原文和新增条目。游戏更新版本后放心重新提取。',
  },
]
</script>

<style scoped>
.help-page {
  max-width: 960px;
}
.toc-card {
  margin-bottom: 12px;
}
.toc {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
}
.sec {
  margin-bottom: 12px;
  scroll-margin-top: 12px;
}
.sec h4 {
  margin: 16px 0 8px;
}
.sec h4:first-of-type {
  margin-top: 4px;
}
.sec ul,
.steps-list {
  padding-left: 22px;
  line-height: 1.9;
}
.flow-steps {
  margin-top: 8px;
}
.kbd {
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  padding: 1px 6px;
  font-family: Consolas, monospace;
  white-space: nowrap;
}
</style>
