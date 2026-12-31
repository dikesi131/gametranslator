<template>
  <div>
    <div class="page-head">
      <h2>游戏项目</h2>
      <el-button type="primary" @click="openCreate">
        <el-icon><Plus /></el-icon>新建项目
      </el-button>
    </div>

    <el-table :data="projects" v-loading="loading" border stripe>
      <el-table-column prop="id" label="ID" width="56" />
      <el-table-column label="名称" min-width="150">
        <template #default="{ row }">
          <b>{{ row.name }}</b>
          <div class="muted small">{{ row.meta?.game_title || '' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="引擎" width="130">
        <template #default="{ row }">
          <el-tag size="small">{{ row.engine }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="游戏目录" min-width="200">
        <template #default="{ row }">
          <span class="muted path">{{ row.game_dir }}</span>
        </template>
      </el-table-column>
      <el-table-column label="进度" width="210">
        <template #default="{ row }">
          <el-progress :percentage="pct(row)" :stroke-width="10" />
          <div class="muted small">
            {{ row.stats.translated }}/{{ row.stats.total }} 条 ·
            字符 {{ row.stats.done_chars }}/{{ row.stats.src_chars }}
          </div>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="610" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="primary" @click="$router.push(`/project/${row.id}`)">工作台</el-button>
          <el-button size="small" :loading="extracting === row.id" @click="extract(row)">提取</el-button>
          <el-button size="small" type="success" @click="openInject(row)">回填</el-button>
          <el-button v-if="row.engine !== 'godot'" size="small" @click="openMedia(row)">资源</el-button>
          <el-button size="small" @click="openImport(row)">导入</el-button>
          <el-button v-if="row.engine.startsWith('rpgmaker')" size="small"
                     @click="openRuntime(row)">运行时</el-button>
          <el-button v-if="row.engine.startsWith('rpgmaker') || row.engine.startsWith('unity')" size="small"
                     @click="openCheat(row)">作弊</el-button>
          <el-dropdown style="margin: 0 12px 0 12px" @command="(c) => doExport(row, c)">
            <el-button size="small">导出<el-icon><ArrowDown /></el-icon></el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="csv">CSV（Excel）</el-dropdown-item>
                <el-dropdown-item command="json">JSON（含定位信息）</el-dropdown-item>
                <el-dropdown-item v-if="row.engine.startsWith('rpgmaker')" command="hendrix">Hendrix CSV（game_messages.csv）</el-dropdown-item>
                <el-dropdown-item v-if="!row.engine.startsWith('unity')" command="mtool">MTool 格式（原文→译文）</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-button size="small" type="danger" plain @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="还没有项目，点击右上角「新建项目」开始" />
      </template>
    </el-table>

    <!-- 新建项目 -->
    <el-dialog v-model="showCreate" title="新建项目" width="540px">
      <el-form label-width="90px">
        <el-form-item label="游戏目录">
          <el-input v-model="form.game_dir" placeholder="游戏根目录，如 /home/user/games/MyGame/original 或 D:\games\MyGame\original">
            <template #append>
              <el-button @click="openBrowse"><el-icon><FolderOpened /></el-icon>浏览</el-button>
            </template>
          </el-input>
        </el-form-item>
        <el-form-item label="项目名称">
          <el-input v-model="form.name" placeholder="留空则使用目录名" />
        </el-form-item>
      </el-form>
      <div class="muted small">自动识别引擎（当前支持 RPG Maker MV/MZ、Pixel Game Maker MV、Unity、TyranoScript）；创建后点「提取」把文本入库。</div>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="create">创建</el-button>
      </template>
    </el-dialog>

    <!-- 目录选择器（服务端浏览本机目录，浏览器无法直接获取绝对路径） -->
    <el-dialog v-model="browseOpen" title="选择游戏目录" width="640px" append-to-body>
      <div class="browse-bar">
        <el-button size="small" :disabled="browseLoading" @click="loadDir(browse.parent ?? '')">
          <el-icon><Top /></el-icon>上级
        </el-button>
        <el-input v-model="pathInput" size="small" placeholder="输入路径回车跳转；清空回车回主目录 / 盘符列表"
                  @keyup.enter="loadDir(pathInput)" />
        <el-button size="small" type="primary" plain @click="loadDir(pathInput)">跳转</el-button>
      </div>
      <div class="dir-list" v-loading="browseLoading">
        <div v-for="d in browse.dirs" :key="d.path" class="dir-item"
             :class="{ selected: selectedDir?.path === d.path }"
             @click="selectedDir = d" @dblclick="loadDir(d.path)">
          <el-icon><Folder /></el-icon>
          <span class="dir-name">{{ d.name }}</span>
          <el-tag v-if="d.game" size="small" type="success">{{ d.game }}</el-tag>
        </div>
        <el-empty v-if="!browse.dirs.length && !browseLoading" description="（无子目录）" :image-size="50" />
      </div>
      <template #footer>
        <span class="muted small browse-tip">单击选中，双击进入；带 MV/MZ 标记的即为可识别的游戏目录</span>
        <el-button @click="browseOpen = false">取消</el-button>
        <el-button type="primary" @click="pickDir">
          选用{{ selectedDir ? `「${selectedDir.name}」` : '当前目录' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 回填 -->
    <el-dialog v-model="showInject" title="回填译文" width="580px">
      <el-form label-width="90px">
        <el-form-item label="模式">
          <el-radio-group v-model="injectForm.mode">
            <el-radio value="patch">生成补丁目录（推荐）</el-radio>
            <el-radio value="game">直接覆盖游戏目录</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="injectForm.mode === 'patch'" label="输出目录">
          <el-input v-model="injectForm.out_dir" :placeholder="`默认: ${defaultOutDir}`" />
          <div class="muted small">只写入发生修改的 data/*.json，可直接作为增量补丁分发</div>
        </el-form-item>
        <el-form-item v-else label=" ">
          <el-alert type="warning" :closable="false"
                    title="将直接修改游戏目录内的 data 文件，请确保已有原版备份（games/<游戏>/original 约定）" />
        </el-form-item>
        <template v-if="isUnity">
          <el-form-item label="导出策略">
            <el-checkbox-group v-model="injectForm.formats">
              <el-checkbox value="autotranslator">AutoTranslator 缓存</el-checkbox>
              <el-checkbox value="static">等长静态补丁</el-checkbox>
              <el-checkbox value="font">字体替换</el-checkbox>
              <el-checkbox value="langfile">语言表写回（StreamingAssets）</el-checkbox>
            </el-checkbox-group>
          </el-form-item>
          <el-form-item v-if="injectForm.formats.includes('font')" label="中文字体 TTF">
            <el-input v-model="injectForm.font_ttf"
                      placeholder="中文字体 TTF/OTF 绝对路径（推荐思源黑体 SC / Noto Sans SC，OFL 可分发；微软雅黑等系统字体禁止再分发）" />
          </el-form-item>
          <el-form-item v-if="injectForm.formats.includes('font')" label="字体资产名">
            <el-input v-model="injectForm.font_names" placeholder="逗号分隔；留空自动（替换除引擎默认字体外全部）" />
          </el-form-item>
          <el-form-item label="语言目录">
            <el-input v-model="injectForm.lang" style="width: 160px" placeholder="zh-CN" />
            <span class="muted small" style="margin-left: 8px">对应 AutoTranslator 配置的 Language 值</span>
          </el-form-item>
        </template>
        <template v-if="tyranoAsar">
          <el-form-item label="asar 布局">
            <el-radio-group v-model="injectForm.tyrano_layout">
              <el-radio value="asar">重打包 app.asar（单文件补丁）</el-radio>
              <el-radio value="dir">解包覆盖目录（免完整性校验风险）</el-radio>
            </el-radio-group>
            <div class="muted small">重打包失败启动时改用覆盖目录：app 目录放入 resources/ 即优先于 asar 加载</div>
          </el-form-item>
        </template>
      </el-form>

      <div v-if="injectPreview" class="inject-preview">
        <el-alert
          :type="injectPreview.errors?.length ? 'error' : 'info'"
          :closable="false"
          :title="`预览：写入 ${injectPreview.summary?.files || 0} 个文件（新增 ${injectPreview.summary?.new || 0}，修改 ${injectPreview.summary?.modified || 0}，无变化 ${injectPreview.summary?.unchanged || 0}），${injectPreview.entries_applied} 条译文`"
        />
        <div v-if="injectPreview.errors?.length" class="inject-errors small">
          错误：{{ injectPreview.errors.join('；') }}
        </div>
        <div v-if="injectPreview.qa_summary" class="muted small" style="margin-top: 6px">
          QA 摘要：{{ injectPreview.qa_summary.total || 0 }} 个问题
          <span v-if="injectPreview.qa_summary.by_severity?.error">
            （错误 {{ injectPreview.qa_summary.by_severity.error }}）
          </span>
          · 未翻译 {{ injectPreview.qa_summary.untranslated || 0 }} 条
        </div>
        <el-table :data="injectPreview.files" size="small" border max-height="220" style="margin-top: 8px">
          <el-table-column prop="path" label="目标文件" min-width="220" />
          <el-table-column label="变更" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.action === 'new' ? 'success' : row.action === 'modified' ? 'warning' : 'info'">
                {{ row.action === 'new' ? '新增' : row.action === 'modified' ? '修改' : '无变化' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="entries" label="条目" width="60" />
          <el-table-column label="大小" width="130">
            <template #default="{ row }">{{ fmtSize(row.size_before) }} → {{ fmtSize(row.size_after) }}</template>
          </el-table-column>
        </el-table>
        <div v-if="injectForm.mode === 'game'" class="muted small" style="margin-top: 6px">
          直接覆盖前会自动备份涉及的文件，并可在「回填历史」一键回滚。
        </div>
      </div>

      <template #footer>
        <el-button size="small" text @click="showHistory = true">历史回填记录</el-button>
        <el-button @click="showInject = false">取消</el-button>
        <el-button :loading="previewLoading" @click="doPreview">预览变更</el-button>
        <el-button type="primary" :loading="injecting" :disabled="!injectPreview"
                   @click="doInject">确认执行回填</el-button>
      </template>
    </el-dialog>

    <InjectHistoryDialog v-model="showHistory" :project-id="current?.id || 0" @rolled-back="load" />

    <!-- 资源提取（CG/音频/视频） -->
    <el-dialog v-model="showMedia" title="提取游戏资源（CG / 音频 / 视频）" width="580px"
               :close-on-click-modal="!mediaJob.running" @closed="onMediaClosed">
      <template v-if="mediaJob.running">
        <el-progress :percentage="mediaPct" :stroke-width="20" text-inside />
        <div class="muted small" style="margin-top: 8px">
          {{ mediaJob.stage || '处理中' }}（{{ mediaJob.done }}/{{ mediaJob.total || '?' }}）
        </div>
        <div class="muted small">Unity 大型游戏需全量加载资产，可能持续数分钟；关闭窗口不会中断任务</div>
        <div style="margin-top: 12px; text-align: right">
          <el-button size="small" type="danger" plain @click="stopMedia">取消任务</el-button>
        </div>
      </template>
      <template v-else>
        <el-form label-width="90px">
          <el-form-item label="提取类别">
            <el-checkbox-group v-model="mediaForm.kinds">
              <el-checkbox value="cg">CG / 图片</el-checkbox>
              <el-checkbox value="audio">音频</el-checkbox>
              <el-checkbox value="video">视频</el-checkbox>
            </el-checkbox-group>
          </el-form-item>
          <el-form-item label="输出目录">
            <el-input v-model="mediaForm.out_dir" :placeholder="`默认: ${mediaDefaultOut}`" />
            <div class="muted small">按 cg / audio / video 子目录输出；加密资源自动解密（RMMV XOR / PGMMV Twofish / Unity 转码导出）</div>
          </el-form-item>
          <template v-if="isUnity">
            <el-form-item label="音频格式">
              <el-select v-model="mediaForm.audio_format" style="width: 160px">
                <el-option label="wav（通用可编辑）" value="wav" />
                <el-option label="none（保留原格式）" value="none" />
              </el-select>
            </el-form-item>
            <el-form-item label="图片格式">
              <el-select v-model="mediaForm.image_format" style="width: 160px">
                <el-option label="png" value="png" />
                <el-option label="jpg" value="jpg" />
                <el-option label="webp" value="webp" />
                <el-option label="none（保留原格式）" value="none" />
              </el-select>
            </el-form-item>
          </template>
        </el-form>
        <el-alert v-if="mediaJob.error" type="error" :closable="false" :title="mediaJob.error"
                  style="margin-top: 4px" />
        <el-alert v-else-if="mediaJob.report" style="margin-top: 4px" :closable="false"
                  :type="mediaJob.report.errors?.length ? 'warning' : 'success'">
          <template #title>
            上次结果（{{ mediaJob.report.engine }}{{ mediaJob.report.cancelled ? ' · 已取消' : '' }}）：
            <template v-for="k in mediaReportKinds" :key="k">
              {{ k }} {{ mediaJob.report[k].files }} 个 / {{ fmtMB(mediaJob.report[k].bytes) }}　
            </template>
            <span v-if="mediaJob.report.errors?.length">错误 {{ mediaJob.report.errors.length }} 条</span>
          </template>
        </el-alert>
      </template>
      <template #footer>
        <el-button @click="showMedia = false">关闭</el-button>
        <el-button v-if="!mediaJob.running" type="primary" @click="startMedia">开始提取</el-button>
      </template>
    </el-dialog>

    <!-- 运行时汉化（Hendrix） -->
    <el-dialog v-model="showRuntime" title="运行时汉化（Hendrix）" width="720px" append-to-body>
      <el-alert type="warning" :closable="false" show-icon style="margin-bottom: 10px">
        <template #title>仅限本机个人使用</template>
        Hendrix 是付费商业插件，不要随补丁/仓库分发。安装器会直接修改游戏目录并写入固定备份
        （plugins.js.bak-i18n、game_messages.csv.bak-telegames 等）。
      </el-alert>

      <div v-if="runtimeStatus" class="runtime-status">
        <div>
          引擎 <b>{{ runtimeStatus.engine }}</b> ·
          CSV
          <b>{{ runtimeStatus.csv_exists ? `${runtimeStatus.csv_rows} 行` : '未生成' }}</b> ·
          插件 <b>{{ runtimeStatus.plugin_installed ? '已安装' : '未安装' }}</b> ·
          DB 已翻译 <b>{{ runtimeStatus.database_translations }}</b>
        </div>
        <div class="muted small">
          安装器：{{ runtimeStatus.installer_available ? '可用' : '未找到' }} ·
          Hendrix 插件：{{ runtimeStatus.hendrix_plugin_available ? '可用' : '未找到' }}
          <br>{{ runtimeStatus.csv_path }}
        </div>
      </div>

      <el-form label-width="110px" style="margin-top: 8px">
        <el-form-item label="译文列">
          <el-select v-model="runtimeForm.lang_column" style="width: 140px">
            <el-option label="zh_TW（Hendrix 默认）" value="zh_TW" />
            <el-option label="jp" value="jp" />
            <el-option label="en" value="en" />
          </el-select>
          <span class="muted small" style="margin-left: 8px">
            插件 Languages 里配置的语言 Symbol 需与列名一致
          </span>
        </el-form-item>
        <el-form-item label="默认语言">
          <el-select v-model="runtimeForm.default_language" style="width: 140px">
            <el-option label="中文（zh_TW）" value="zh_TW" />
            <el-option label="日语（jp）" value="jp" />
          </el-select>
        </el-form-item>
        <el-form-item label="安装选项">
          <el-checkbox v-model="runtimeForm.partial_matching">Partial Matching</el-checkbox>
          <el-checkbox v-model="runtimeForm.use_cache">翻译缓存</el-checkbox>
          <el-checkbox v-model="runtimeForm.install_name_window">名字窗口补丁（MV）</el-checkbox>
        </el-form-item>
        <el-form-item label="其他">
          <el-checkbox v-model="runtimeForm.force">force（替换不同插件/文件）</el-checkbox>
          <el-checkbox v-model="runtimeForm.reset_config">重置 config.rpgsave（备份后删除）</el-checkbox>
        </el-form-item>
      </el-form>

      <el-space wrap>
        <el-button size="small" :loading="runtimeBusy" @click="runtimeSync(true)">预览合并</el-button>
        <el-button size="small" type="primary" :loading="runtimeBusy" @click="runtimeSync(false)">
          写入 / 更新 CSV
        </el-button>
        <el-button size="small" :loading="runtimeBusy" @click="runtimeInstall(true)">预览安装</el-button>
        <el-button size="small" type="success" :loading="runtimeBusy" @click="runtimeInstall(false)">
          执行安装 / 修复
        </el-button>
        <el-button size="small" :loading="runtimeBusy" @click="runtimeCheck">检查</el-button>
        <el-button size="small" :loading="coverageLoading" @click="runtimeCoverage">覆盖率检查</el-button>
        <el-button size="small" @click="openNames">说话人名字</el-button>
        <el-button size="small" type="danger" plain :loading="runtimeBusy" @click="runtimeUninstall">
          卸载
        </el-button>
      </el-space>

      <div v-if="coverage" class="coverage-box">
        <div>
          覆盖率：CSV {{ coverage.csv_rows }} 行（有效 {{ coverage.csv_effective }}）·
          精确 {{ coverage.exact }} · 片段 {{ coverage.partial }} ·
          未覆盖 {{ coverage.uncovered }}（含假名 {{ coverage.uncovered_kana }}）·
          DB 已译 {{ coverage.db_translated }}
        </div>
        <div style="margin: 6px 0">
          <el-button size="small" @click="downloadUncovered">导出未覆盖 CSV</el-button>
        </div>
        <el-table
          v-if="coverage.uncovered_samples?.length"
          :data="coverage.uncovered_samples"
          size="small"
          border
          max-height="180"
        >
          <el-table-column prop="kind" label="kind" width="100" />
          <el-table-column prop="file" label="文件" width="150" />
          <el-table-column prop="source" label="未覆盖原文" />
        </el-table>
      </div>

      <pre v-if="runtimeLog" class="runtime-log">{{ runtimeLog }}</pre>
      <template #footer>
        <el-button @click="showRuntime = false">关闭</el-button>
      </template>
    </el-dialog>

    <CheatDialog v-model="showCheat" :project="cheatProject" />
    <ImportDialog
      v-model="showImport"
      :project-id="importProject?.id || 0"
      :engine="importProject?.engine || ''"
      @done="load"
    />
    <NamesDialog
      v-model="showNames"
      :project-id="namesProjectId"
      @done="loadRuntimeStatus"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'
import { api } from '../api'
import CheatDialog from '../components/CheatDialog.vue'
import ImportDialog from '../components/ImportDialog.vue'
import NamesDialog from '../components/NamesDialog.vue'
import InjectHistoryDialog from '../components/InjectHistoryDialog.vue'

const router = useRouter()
const projects = ref([])
const loading = ref(false)
const extracting = ref(0)
const showCreate = ref(false)
const creating = ref(false)
const form = ref({ name: '', game_dir: '' })
const showInject = ref(false)
const injecting = ref(false)
const previewLoading = ref(false)
const injectPreview = ref(null)
const showHistory = ref(false)
const injectForm = ref({
  mode: 'patch', out_dir: '',
  formats: ['autotranslator'], font_ttf: '', font_names: '', lang: 'zh-CN',
  tyrano_layout: 'asar',
})
const current = ref(null)
const isUnity = computed(() => (current.value?.engine || '').startsWith('unity'))
const isTyrano = computed(() => (current.value?.engine || '') === 'tyrano')
const tyranoAsar = computed(() => isTyrano.value && current.value?.meta?.layout === 'asar')

// ---- 资源提取（后台任务 + 轮询）----
const showMedia = ref(false)
const mediaForm = ref({ kinds: ['cg', 'audio', 'video'], out_dir: '', audio_format: 'wav', image_format: 'png' })
const mediaJob = ref({ running: false, stage: '', done: 0, total: 0, error: null, report: null })
let mediaPoll = null

// ---- 运行时汉化（Hendrix）----
const showRuntime = ref(false)
const runtimeProject = ref(null)
const runtimeStatus = ref(null)
const runtimeBusy = ref(false)
const runtimeLog = ref('')
const coverage = ref(null)
const coverageLoading = ref(false)
const runtimeForm = ref({
  lang_column: 'zh_TW',
  default_language: 'zh_TW',
  partial_matching: true,
  use_cache: true,
  install_name_window: true,
  force: false,
  reset_config: false,
})
const showImport = ref(false)
const importProject = ref(null)
const showNames = ref(false)
const namesProjectId = ref(0)
const showCheat = ref(false)
const cheatProject = ref(null)

function openCheat(row) {
  cheatProject.value = row
  showCheat.value = true
}

function openImport(row) {
  importProject.value = row
  showImport.value = true
}

function openNames() {
  namesProjectId.value = runtimeProject.value?.id || 0
  showNames.value = true
}

function parentDir(p) {
  const clean = (p || '').replace(/[\\/]+$/, '')
  const i = Math.max(clean.lastIndexOf('\\'), clean.lastIndexOf('/'))
  return i >= 0 ? clean.slice(0, i) : '.'
}
function joinPath(parent, name) {
  const sep = parent.includes('\\') ? '\\' : '/'
  return `${parent}${sep}${name}`
}

const mediaDefaultOut = computed(() => {
  if (!current.value) return ''
  return joinPath(parentDir(current.value.game_dir), 'media')
})
const mediaPct = computed(() =>
  mediaJob.value.total
    ? Math.min(99, Math.round((mediaJob.value.done * 100) / mediaJob.value.total))
    : 0)
const mediaReportKinds = computed(() =>
  ['cg', 'audio', 'video'].filter((k) => mediaJob.value.report?.[k]))
const fmtMB = (b) => `${((b || 0) / 1048576).toFixed(1)} MB`

async function openMedia(row) {
  current.value = row
  mediaForm.value = { kinds: ['cg', 'audio', 'video'], out_dir: '', audio_format: 'wav', image_format: 'png' }
  try {
    mediaJob.value = await api.get(`/api/projects/${row.id}/media/status`)
  } catch {
    mediaJob.value = { running: false, stage: '', done: 0, total: 0, error: null, report: null }
  }
  showMedia.value = true
  if (mediaJob.value.running) startMediaPoll()
}

async function startMedia() {
  if (!mediaForm.value.kinds.length) return ElMessage.warning('请至少选择一个提取类别')
  try {
    mediaJob.value = await api.post(`/api/projects/${current.value.id}/media/extract`, {
      kinds: mediaForm.value.kinds,
      out_dir: mediaForm.value.out_dir.trim() || null,
      audio_format: mediaForm.value.audio_format,
      image_format: mediaForm.value.image_format,
    })
    startMediaPoll()
  } catch { /* 已提示 */ }
}

function startMediaPoll() {
  stopMediaPoll()
  mediaPoll = setInterval(pollMedia, 800)
}

function stopMediaPoll() {
  if (mediaPoll) { clearInterval(mediaPoll); mediaPoll = null }
}

function onMediaClosed() {
  stopMediaPoll()   // 任务仍在后台运行，重新打开对话框会继续轮询
}

async function pollMedia() {
  if (!current.value) return stopMediaPoll()
  let j
  try {
    j = await api.get(`/api/projects/${current.value.id}/media/status`)
  } catch {
    return stopMediaPoll()
  }
  const wasRunning = mediaJob.value.running
  mediaJob.value = j
  if (j.running || !wasRunning) return
  stopMediaPoll()
  if (j.error) {
    ElNotification({ title: '资源提取失败', message: j.error, type: 'error', duration: 0 })
    return
  }
  const r = j.report || {}
  const parts = ['cg', 'audio', 'video']
    .filter((k) => r[k])
    .map((k) => `${k}: ${r[k].files} 个文件 / ${fmtMB(r[k].bytes)}`)
  ElNotification({
    title: r.cancelled ? '资源提取已取消' : '资源提取完成',
    message: (parts.join('\n') || '（无匹配文件）') +
      `\n输出 → ${r.out_dir || mediaJob.value.out_dir}` +
      (r.errors?.length ? `\n错误 ${r.errors.length} 条（详见对话框）` : ''),
    type: r.errors?.length ? 'warning' : 'success',
    duration: 0,
  })
}

async function stopMedia() {
  try {
    await api.post(`/api/projects/${current.value.id}/media/stop`)
    ElMessage.info('已发送取消请求，任务将在当前文件处理后停止')
  } catch { /* 已提示 */ }
}

// ---- 运行时汉化（Hendrix）----
async function openRuntime(row) {
  runtimeProject.value = row
  runtimeStatus.value = null
  runtimeLog.value = ''
  coverage.value = null
  runtimeForm.value.lang_column = 'zh_TW'
  showRuntime.value = true
  await loadRuntimeStatus()
}

async function runtimeCoverage() {
  coverageLoading.value = true
  try {
    coverage.value = await api.get(
      `/api/projects/${runtimeProject.value.id}/runtime/coverage?limit=100`)
  } catch { /* 已提示 */ } finally {
    coverageLoading.value = false
  }
}

function downloadUncovered() {
  api.download(
    `/api/projects/${runtimeProject.value.id}/runtime/coverage?format=csv`,
    `project_${runtimeProject.value.id}_uncovered.csv`)
}

async function loadRuntimeStatus() {
  if (!runtimeProject.value) return
  try {
    runtimeStatus.value = await api.get(`/api/projects/${runtimeProject.value.id}/runtime/status`)
  } catch { /* 已提示 */ }
}

function runtimeResult(r, title, partialOk = false) {
  let text = r.log || JSON.stringify(r, null, 2)
  if (r.csv_error) text += `\nCSV: ${r.csv_error}`
  if (r.csv) text += `\nCSV 统计: ${JSON.stringify(r.csv)}`
  runtimeLog.value = text
  if (r.ok === false) {
    if (partialOk) ElMessage.warning(`${title}：未安装/部分失败`)
    else ElMessage.error(`${title}：失败`)
  } else {
    ElMessage.success(title)
  }
  loadRuntimeStatus()
}

async function runtimeSync(dry) {
  runtimeBusy.value = true
  try {
    const r = await api.post(`/api/projects/${runtimeProject.value.id}/runtime/sync-csv`, {
      lang_column: runtimeForm.value.lang_column,
      dry_run: dry,
    })
    runtimeResult(r, dry ? '合并预览完成' : 'CSV 已写入')
  } catch { /* 已提示 */ } finally {
    runtimeBusy.value = false
  }
}

async function runtimeInstall(dry) {
  runtimeBusy.value = true
  try {
    const r = await api.post(`/api/projects/${runtimeProject.value.id}/runtime/install`, {
      ...runtimeForm.value,
      dry_run: dry,
    })
    runtimeResult(r, dry ? '安装预览完成' : '安装/修复完成')
  } catch { /* 已提示 */ } finally {
    runtimeBusy.value = false
  }
}

async function runtimeCheck() {
  runtimeBusy.value = true
  try {
    const r = await api.post(`/api/projects/${runtimeProject.value.id}/runtime/check`, {})
    runtimeResult(r, '检查完成', true)
  } catch { /* 已提示 */ } finally {
    runtimeBusy.value = false
  }
}

async function runtimeUninstall() {
  try {
    await ElMessageBox.confirm(
      '将恢复安装器生成的备份并删除 Hendrix / CSV / 名字窗口插件。确定继续？',
      '卸载运行时汉化',
      { type: 'warning' },
    )
  } catch {
    return
  }
  runtimeBusy.value = true
  try {
    const r = await api.post(`/api/projects/${runtimeProject.value.id}/runtime/uninstall`, {})
    runtimeResult(r, '卸载完成')
  } catch { /* 已提示 */ } finally {
    runtimeBusy.value = false
  }
}

const defaultOutDir = computed(() => {
  if (!current.value) return ''
  return joinPath(joinPath(parentDir(current.value.game_dir), 'translated'), current.value.name)
})

const pct = (row) =>
  row.stats.total ? Math.round((row.stats.translated * 100) / row.stats.total) : 0

async function load() {
  loading.value = true
  try {
    projects.value = await api.get('/api/projects')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.value = { name: '', game_dir: '' }
  showCreate.value = true
}

// ---- 目录选择器 ----
const browseOpen = ref(false)
const browseLoading = ref(false)
const browse = ref({ path: '', parent: null, dirs: [] })
const pathInput = ref('')
const selectedDir = ref(null)

function openBrowse() {
  browseOpen.value = true
  selectedDir.value = null
  loadDir(form.value.game_dir.trim() || '')
}

async function loadDir(path) {
  browseLoading.value = true
  selectedDir.value = null
  try {
    browse.value = await api.get('/api/fs/list?path=' + encodeURIComponent(path || ''))
    pathInput.value = browse.value.path
  } catch {
    if (path) await loadDir('')   // 路径无效时退回盘符列表
  } finally {
    browseLoading.value = false
  }
}

function pickDir() {
  const target = selectedDir.value?.path || browse.value.path
  if (!target) return ElMessage.warning('请先进入某个目录，或单击选中一个目录')
  form.value.game_dir = target
  browseOpen.value = false
}

async function create() {
  if (!form.value.game_dir.trim()) return ElMessage.warning('请填写游戏目录')
  creating.value = true
  try {
    const p = await api.post('/api/projects', form.value)
    showCreate.value = false
    ElMessage.success(`项目「${p.name}」创建成功（引擎: ${p.engine}），正在提取文本…`)
    await load()
    await extract(p)
  } catch { /* 已提示 */ } finally {
    creating.value = false
  }
}

async function extract(row) {
  extracting.value = row.id
  try {
    const job = await api.post(`/api/projects/${row.id}/extract/start`)
    const timer = setInterval(async () => {
      try {
        const j = await api.get(`/api/tasks/${job.id}`)
        if (j.running) return
        clearInterval(timer)
        extracting.value = 0
        if (j.status === 'failed' || j.error) {
          ElNotification({ title: '提取失败', message: j.error || '未知错误', type: 'error', duration: 0 })
        } else if (j.status === 'cancelled') {
          ElMessage.info('提取任务已取消')
        } else {
          const r = j.result || {}
          ElNotification({
            title: '提取完成',
            message: `共 ${r.extracted || 0} 条（新增 ${r.new || 0}，更新 ${r.updated_existing || 0}）${r.meta?.game_title ? ' · ' + r.meta.game_title : ''}`,
            type: 'success',
          })
          await load()
        }
      } catch {
        clearInterval(timer)
        extracting.value = 0
      }
    }, 800)
  } catch { /* 已提示 */ extracting.value = 0 }
}

function openInject(row) {
  current.value = row
  injectPreview.value = null
  injectForm.value = {
    mode: 'patch', out_dir: '',
    formats: ['autotranslator'], font_ttf: '', font_names: '', lang: 'zh-CN',
    tyrano_layout: 'asar',
  }
  showInject.value = true
}

function injectPayload() {
  const body = { mode: injectForm.value.mode }
  if (injectForm.value.mode === 'patch' && injectForm.value.out_dir.trim()) {
    body.out_dir = injectForm.value.out_dir.trim()
  }
  if (isUnity.value) {
    body.options = {
      formats: injectForm.value.formats,
      lang: injectForm.value.lang.trim() || 'zh-CN',
    }
    if (injectForm.value.formats.includes('font')) {
      body.options.font_ttf = injectForm.value.font_ttf.trim()
      body.options.font_names = injectForm.value.font_names.trim()
    }
  }
  if (isTyrano.value) {
    body.options = { layout: injectForm.value.tyrano_layout }
  }
  return body
}

function waitTask(jobId, timeoutMs = 10 * 60 * 1000) {
  return new Promise((resolve, reject) => {
    const started = Date.now()
    const timer = setInterval(async () => {
      try {
        const j = await api.get(`/api/tasks/${jobId}`)
        if (j.running) {
          if (Date.now() - started > timeoutMs) {
            clearInterval(timer)
            reject(new Error('任务等待超时，请在后台任务中查看状态'))
          }
          return
        }
        clearInterval(timer)
        resolve(j)
      } catch (e) {
        clearInterval(timer)
        reject(e)
      }
    }, 600)
  })
}

async function doPreview() {
  previewLoading.value = true
  injectPreview.value = null
  try {
    const job = await api.post(
      `/api/projects/${current.value.id}/inject/preview`,
      { ...injectPayload(), background: true })
    const done = await waitTask(job.id)
    if (done.status === 'failed' || done.error) {
      ElMessage.error(done.error || '预览失败')
      return
    }
    if (done.status === 'cancelled') {
      ElMessage.info('预览已取消')
      return
    }
    injectPreview.value = done.result
    if (injectPreview.value?.errors?.length) {
      ElMessage.warning('预览发现错误，请先修复后再执行')
    }
  } catch { /* 已提示 */ } finally {
    previewLoading.value = false
  }
}

async function doInject() {
  if (injectPreview.value?.errors?.length) {
    return ElMessage.warning('预览存在错误，无法执行回填')
  }
  injecting.value = true
  try {
    const job = await api.post(
      `/api/projects/${current.value.id}/inject`,
      {
        ...injectPayload(),
        preview_id: injectPreview.value?.preview_id,
        background: true,
      })
    const done = await waitTask(job.id)
    if (done.status === 'failed' || done.error) {
      ElMessage.error(done.error || '回填失败')
      return
    }
    const r = done.result || {}
    showInject.value = false
    let msg = `写入 ${r.files_written?.length || 0} 个文件 / ${r.entries_applied} 条译文 → ${r.out_dir}`
    const st = r.strategies || {}
    if (st.static) {
      msg += `\n静态补丁：替换 ${st.static.replacements} 处（${st.static.files.length} 个文件），${st.static.skipped_unequal} 条因不等长跳过`
    }
    if (st.font && st.font.replaced) {
      msg += `\n字体替换：${st.font.replaced.length} 处`
    }
    if (r.verify) msg += `\n验证：${r.verify.ok ? '通过' : '未通过'}`
    if (r.operation_id) msg += `\n操作 #${r.operation_id}`
    if (r.backup) msg += '\n已自动备份，可在「回填记录」中回滚'
    if (r.errors?.length) msg += `\n错误: ${r.errors.join('; ')}`
    ElNotification({
      title: r.verify?.ok === false ? '回填完成但验证未通过' : '回填完成',
      message: msg,
      type: r.errors?.length || r.verify?.ok === false ? 'warning' : 'success',
      duration: 0,
    })
    await load()
  } catch { /* 已提示 */ } finally {
    injecting.value = false
  }
}

function doExport(row, format) {
  const ext = format === 'json' || format === 'mtool' ? 'json' : 'csv'
  api.download(`/api/projects/${row.id}/export?format=${format}`, `project_${row.id}.${ext}`)
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除项目「${row.name}」？已录入的译文将一并删除（游戏文件不受影响）。`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.del(`/api/projects/${row.id}`)
  ElMessage.success('已删除')
  await load()
}

watch(injectForm, () => {
  injectPreview.value = null
}, { deep: true })

onMounted(load)
onUnmounted(stopMediaPoll)
</script>

<style scoped>
.browse-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
.dir-list {
  height: 360px;
  overflow-y: auto;
  border: 1px solid var(--el-border-color-light);
  border-radius: 4px;
}
.dir-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  cursor: pointer;
}
.dir-item:hover {
  background: var(--el-fill-color-light);
}
.dir-item.selected {
  background: var(--el-color-primary-light-9);
}
.dir-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.browse-tip {
  float: left;
  line-height: 32px;
  max-width: 380px;
}
.runtime-status {
  padding: 8px 10px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
}
.coverage-box {
  margin-top: 10px;
  padding: 8px 10px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
  font-size: 13px;
}
.runtime-log {
  max-height: 260px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 12px;
  background: var(--el-fill-color-light);
  padding: 8px;
  margin-top: 10px;
  border-radius: 4px;
}
</style>
