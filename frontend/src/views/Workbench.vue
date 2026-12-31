<template>
  <div v-loading="loading">
    <!-- 项目信息与统计 -->
    <el-card shadow="never" class="stat-card">
      <div class="stat-row">
        <div>
          <h2>
            <el-button text @click="$router.push('/')"><el-icon><Back /></el-icon></el-button>
            {{ project.name }}
            <el-tag size="small">{{ project.engine }}</el-tag>
          </h2>
          <div class="muted small path">{{ project.game_dir }}</div>
        </div>
        <div class="stats">
          <el-statistic :title="$t('总条目')" :value="stats.total || 0" />
          <el-statistic :title="$t('已翻译')" :value="stats.translated || 0" />
          <el-statistic :title="$t('机翻待校')" :value="stats.by_status?.mt || 0" />
          <el-statistic :title="$t('已校对')" :value="stats.by_status?.reviewed || 0" />
          <div class="progress-wrap">
            <div class="muted small mb">{{ $t('按字符进度') }}</div>
            <el-progress :percentage="charPct" :stroke-width="10" />
          </div>
        </div>
      </div>
    </el-card>

    <ProjectOverview ref="overviewRef" :project-id="pid" @action="handleOverviewAction" />

    <el-card shadow="never">
      <!-- 筛选与操作 -->
      <div class="toolbar">
        <el-select v-model="filter.kind" placeholder="kind" clearable style="width: 150px" @change="reload(1)">
          <el-option v-for="k in kinds" :key="k" :label="k" :value="k" />
        </el-select>
        <el-select v-model="filter.file" :placeholder="$t('文件')" clearable filterable style="width: 190px" @change="reload(1)">
          <el-option v-for="f in files" :key="f" :label="f" :value="f" />
        </el-select>
        <el-select v-model="filter.status" :placeholder="$t('状态')" clearable style="width: 120px" @change="reload(1)">
          <el-option :label="$t('未翻')" value="new" />
          <el-option :label="$t('机翻')" value="mt" />
          <el-option :label="$t('已翻')" value="done" />
          <el-option :label="$t('已校对')" value="reviewed" />
        </el-select>
        <el-input v-model="filter.q" :placeholder="$t('搜索原文/译文…')" clearable style="width: 200px"
                  @keyup.enter="reload(1)" @clear="reload(1)" />
        <el-button type="primary" @click="reload(1)">{{ $t('查询') }}</el-button>
        <el-button @click="resetFilter">{{ $t('重置') }}</el-button>
        <div class="spacer" />
        <el-button type="warning" :disabled="job?.running" @click="startTranslate">
          <el-icon><MagicStick /></el-icon>
          {{ selection.length ? $t('机翻选中 {0} 条', { 0: selection.length }) : $t('机翻全部未翻译') }}
        </el-button>
        <el-dropdown :disabled="!selection.length" @command="bulkStatus">
          <el-button>{{ $t('标记选中') }}<el-icon><ArrowDown /></el-icon></el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="done">{{ $t('已翻') }}</el-dropdown-item>
              <el-dropdown-item command="reviewed">{{ $t('已校对') }}</el-dropdown-item>
              <el-dropdown-item command="new">{{ $t('未翻（清除状态）') }}</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button @click="openReplace">{{ $t('workbench.replace') }}</el-button>
        <el-button @click="showQa = true">{{ $t('workbench.qa') }}</el-button>
        <el-button @click="showInjectHistory = true">{{ $t('workbench.history') }}</el-button>
        <el-button @click="exportCsv">{{ $t('workbench.exportCsv') }}</el-button>
      </div>

      <!-- 条目表 -->
      <el-table :data="items" border size="small" height="calc(100vh - 360px)"
                @selection-change="(s) => (selection = s)" :row-class-name="rowClass">
        <el-table-column type="selection" width="36" />
        <el-table-column prop="id" label="#" width="66" />
        <el-table-column label="kind" width="118">
          <template #default="{ row }">
            <el-tag size="small" :type="kindTag(row.kind)">{{ row.kind }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="$t('位置 / 上下文')" width="210">
          <template #default="{ row }">
            <el-tooltip placement="top" :content="`${row.file}\n${row.json_path}\n${ctxText(row)}`">
              <span class="muted small ellipsis">{{ row.file }}<br />{{ ctxShort(row) }}</span>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column :label="$t('原文')" min-width="250">
          <template #default="{ row }"><div class="cell-text">{{ row.source }}</div></template>
        </el-table-column>
        <el-table-column :label="$t('译文')" min-width="250">
          <template #header>{{ $t('译文') }}<el-tooltip placement="top"
                        :content="$t('Ctrl+Enter：未翻→已翻（需已输入译文）；机翻→已校对。已翻/已校对状态仅保存文本，不再流转。Ctrl+↑/↓：跳到上一条/下一条（页边界自动翻页）')">
              <el-icon class="th-hint"><QuestionFilled /></el-icon>
            </el-tooltip>
          </template>
          <template #default="{ row }">
            <el-input v-model="row.translation" type="textarea" :autosize="{ minRows: 1, maxRows: 6 }"
                      @blur="saveEntry(row)" @keydown.ctrl.enter.prevent="quickConfirm(row)"
                      :placeholder="$t('点击输入译文，失焦自动保存；Ctrl+Enter 保存并流转；Ctrl+↑/↓ 切换上/下一条')" />
          </template>
        </el-table-column>
        <el-table-column :label="$t('状态')" width="106">
          <template #default="{ row }">
            <el-select v-model="row.status" size="small" @change="saveEntry(row)">
              <el-option :label="$t('未翻')" value="new" />
              <el-option :label="$t('机翻')" value="mt" />
              <el-option :label="$t('已翻')" value="done" />
              <el-option :label="$t('已校对')" value="reviewed" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column :label="$t('详情')" width="72" fixed="right">
          <template #default="{ row }">
            <el-button size="small" text type="primary" @click="openEntryDetail(row)">{{ $t('上下文') }}</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination class="pager" layout="total, sizes, prev, pager, next, jumper"
                     :total="total" v-model:current-page="page" v-model:page-size="size"
                     :page-sizes="[50, 100, 200, 500]"
                     @current-change="reload()" @size-change="reload(1)" />
    </el-card>

    <!-- 机翻进度 -->
    <el-dialog v-model="jobDialog" :title="$t('批量机翻')" width="440px" :close-on-click-modal="false"
               :close-on-press-escape="!job?.running" :show-close="!job?.running">
      <el-progress :percentage="jobPct" :stroke-width="20" text-inside
                   :status="job?.error ? 'exception' : job?.running ? '' : 'success'" />
      <p>
        {{ $t('已完成 {0} / {1}', { 0: job?.done || 0, 1: job?.total || 0 }) }}
        <span v-if="job?.tm_hits">{{ $t('（记忆命中 {0}）', { 0: job.tm_hits }) }}</span>
        <span v-if="job?.failed" class="err">{{ $t('，失败 {0}', { 0: job.failed }) }}</span>
      </p>
      <p v-if="job?.fallback_done || job?.fallback_failed" class="muted small">
        {{ $t('免费接口降级：成功 {0} 条', { 0: job.fallback_done || 0 }) }}
        <span v-if="job?.fallback_failed" class="err">{{ $t('，失败 {0}', { 0: job.fallback_failed }) }}</span>
        <span v-if="job?.fallback_only">{{ $t('（未配置 LLM，全部走免费接口）') }}</span>
      </p>
      <p v-if="job?.skipped" class="muted small">{{ $t('已按「设置 → 机翻跳过分类」排除 {0} 条（不消耗额度）', { 0: job.skipped }) }}</p>
      <p v-if="job?.last_error" class="err small">{{ $t('最近错误: {0}', { 0: job.last_error }) }}</p>
      <p v-if="job?.error" class="err small">{{ $t('任务错误: {0}', { 0: job.error }) }}</p>
      <template #footer>
        <el-button v-if="job?.running" type="danger" @click="stopJob">{{ $t('停止') }}</el-button>
        <template v-else>
          <el-button v-if="job?.failed" type="warning" @click="retryFailed">{{ $t('重试失败项（{0}）', { 0: job.failed }) }}</el-button>
          <el-button type="primary" @click="closeJob">{{ $t('完成') }}</el-button>
        </template>
      </template>
    </el-dialog>

    <el-drawer v-model="detailOpen" :title="$t('条目上下文与建议')" size="440px" append-to-body>
      <div v-if="detailLoading" class="muted small">{{ $t('加载中…') }}</div>
      <div v-else-if="detailContext">
        <div class="context-block">
          <div class="muted small">{{ detailContext.entry.kind }} · {{ detailContext.entry.file }}</div>
          <div class="muted small path">{{ detailContext.entry.json_path }}</div>
          <div class="ctx-label">{{ $t('原文') }}</div>
          <div class="ctx-text">{{ detailContext.entry.source }}</div>
          <div class="ctx-label">{{ $t('译文') }}</div>
          <div class="ctx-text">{{ detailContext.entry.translation || $t('（空）') }}</div>
          <div v-if="ctxEntries.length" class="muted small" style="margin-top: 6px">
            {{ $t('上下文：{0}', { 0: ctxEntries.map(([k, v]) => `${k}=${v}`).join(' · ') }) }}
          </div>
        </div>

        <el-divider content-position="left">{{ $t('术语表建议') }}</el-divider>
        <div v-if="detailSuggestions?.glossary?.length">
          <div v-for="g in detailSuggestions.glossary" :key="g.term" class="suggest-row">
            <span><b>{{ g.term }}</b> → {{ g.translation }}</span>
            <span>
              <el-button size="small" text type="primary" @click="applySuggestion(g.translation, false)">{{ $t('替换') }}</el-button>
              <el-button size="small" text @click="applySuggestion(g.translation, true)">{{ $t('追加') }}</el-button>
            </span>
          </div>
        </div>
        <div v-else class="muted small">{{ $t('没有命中的术语') }}</div>

        <el-divider content-position="left">{{ $t('翻译记忆 / 同原文译法') }}</el-divider>
        <div v-if="detailSuggestions?.tm_exact" class="suggest-row">
          <span>TM：{{ detailSuggestions.tm_exact }}</span>
          <el-button size="small" text type="primary" @click="applySuggestion(detailSuggestions.tm_exact, false)">{{ $t('替换') }}</el-button>
        </div>
        <div v-for="s in detailSuggestions?.same_source || []" :key="s.translation" class="suggest-row">
          <span>{{ s.translation }} <span class="muted small">{{ $t('（{0} 次 · {1}）', { 0: s.c, 1: s.status }) }}</span></span>
          <el-button size="small" text type="primary" @click="applySuggestion(s.translation, false)">{{ $t('使用') }}</el-button>
        </div>
        <div v-if="!detailSuggestions?.tm_exact && !(detailSuggestions?.same_source || []).length" class="muted small">{{ $t('暂无翻译记忆或同原文译法') }}</div>

        <el-divider content-position="left">{{ $t('前后文') }}</el-divider>
        <div v-for="e in detailContext.before || []" :key="'b' + e.id" class="neighbor-item muted small">
          #{{ e.id }} · {{ e.source }}
        </div>
        <div class="neighbor-item neighbor-current">
          #{{ detailContext.entry.id }} · {{ detailContext.entry.source }}
        </div>
        <div v-for="e in detailContext.after || []" :key="'a' + e.id" class="neighbor-item muted small">
          #{{ e.id }} · {{ e.source }}
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="showReplace" :title="$t('查找替换')" width="640px" append-to-body>
      <el-form label-width="90px" size="small">
        <el-form-item :label="$t('查找内容')">
          <el-input v-model="replaceForm.query" :placeholder="$t('要查找的文本或正则')" />
        </el-form-item>
        <el-form-item :label="$t('替换为')">
          <el-input v-model="replaceForm.replacement" :placeholder="$t('替换后的文本（可空）')" />
        </el-form-item>
        <el-form-item :label="$t('范围与字段')">
          <el-space wrap>
            <el-select v-model="replaceForm.scope" style="width: 150px">
              <el-option :label="$t('当前页')" value="page" />
              <el-option :label="$t('当前筛选结果')" value="filter" />
              <el-option :label="$t('全部项目')" value="all" />
            </el-select>
            <el-select v-model="replaceForm.field" style="width: 110px">
              <el-option :label="$t('译文')" value="translation" />
              <el-option :label="$t('原文')" value="source" />
            </el-select>
            <el-checkbox v-model="replaceForm.use_regex">{{ $t('正则') }}</el-checkbox>
            <el-checkbox v-model="replaceForm.case_sensitive">{{ $t('区分大小写') }}</el-checkbox>
            <el-checkbox v-model="replaceForm.translated_only">{{ $t('仅已有译文') }}</el-checkbox>
          </el-space>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="replacePreview"
        type="info"
        :closable="false"
        :title="$t('预览匹配 {0} 条', { 0: replacePreview.count })"
      />
      <el-table v-if="replacePreview?.samples?.length" :data="replacePreview.samples" size="small" border max-height="220" style="margin-top: 8px">
        <el-table-column prop="entry_id" label="#" width="56" />
        <el-table-column prop="before" :label="$t('替换前')" show-overflow-tooltip />
        <el-table-column prop="after" :label="$t('替换后')" show-overflow-tooltip />
      </el-table>
      <template #footer>
        <el-button @click="showReplace = false">{{ $t('取消') }}</el-button>
        <el-button :loading="replaceLoading" @click="previewReplace">{{ $t('预览') }}</el-button>
        <el-button type="primary" :loading="replaceBusy" :disabled="!replacePreview?.count" @click="applyReplace">{{ $t('确认替换') }}</el-button>
      </template>
    </el-dialog>

    <QaPanel v-model="showQa" :project-id="pid" @locate="locateEntry" />
    <InjectHistoryDialog v-model="showInjectHistory" :project-id="pid" @rolled-back="onRolledBack" />
  </div>
</template>

<script setup>
import { t } from '../i18n'

import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import ProjectOverview from '../components/ProjectOverview.vue'
import QaPanel from '../components/QaPanel.vue'
import InjectHistoryDialog from '../components/InjectHistoryDialog.vue'

const route = useRoute()
const router = useRouter()
const pid = Number(route.params.id)
const overviewRef = ref(null)
const showQa = ref(false)
const showInjectHistory = ref(false)
const highlightId = ref(0)
const detailOpen = ref(false)
const detailLoading = ref(false)
const detailContext = ref(null)
const detailSuggestions = ref(null)
const detailRow = ref(null)
const showReplace = ref(false)
const replaceLoading = ref(false)
const replaceBusy = ref(false)
const replacePreview = ref(null)
const replaceForm = reactive({
  query: '',
  replacement: '',
  scope: 'filter',
  field: 'translation',
  use_regex: false,
  case_sensitive: true,
  translated_only: false,
})
const ctxEntries = computed(() => Object.entries(detailContext.value?.entry?.context || {}))

const project = ref({})
const stats = ref({})
const kinds = ref([])
const files = ref([])
const items = ref([])
const total = ref(0)
const page = ref(1)
const size = ref(100)
const filter = reactive({ kind: '', file: '', status: '', q: '' })
const selection = ref([])
const loading = ref(false)
const job = ref(null)
const jobDialog = ref(false)
let pollTimer = null

const charPct = computed(() =>
  stats.value.src_chars ? Math.round((stats.value.done_chars * 100) / stats.value.src_chars) : 0)
const jobPct = computed(() =>
  job.value?.total ? Math.round(((job.value.done + job.value.failed) * 100) / job.value.total) : 0)

const KIND_TAG = {
  dialogue: '', choice: 'success', choice_label: 'info', scroll_text: '',
  comment: 'warning', script: 'danger', plugin_command: 'warning',
  term: 'info', type_name: 'info', name: 'info',
}
const kindTag = (k) => KIND_TAG[k] ?? ''
const rowClass = ({ row }) => {
  const classes = []
  if (row.translation) classes.push('row-done')
  if (highlightId.value && row.id === highlightId.value) classes.push('row-focus')
  return classes.join(' ')
}

function ctxText(row) {
  return Object.entries(row.context || {}).map(([k, v]) => `${k}=${v}`).join('  ')
}
function ctxShort(row) {
  const c = row.context || {}
  const parts = []
  if (c.map) parts.push(c.map)
  if (c.event_name) parts.push(c.event_name)
  if (c.record_name) parts.push(c.record_name)
  if (c.lines > 1) parts.push(t('{0}行', [c.lines]))
  return parts.join(' · ') || row.json_path.split('.').pop()
}

async function loadProject() {
  project.value = await api.get(`/api/projects/${pid}`)
  stats.value = await api.get(`/api/projects/${pid}/stats`)
}

async function loadFilters() {
  const f = await api.get(`/api/projects/${pid}/filters`)
  kinds.value = f.kinds
  files.value = f.files
}

async function reload(p) {
  if (p) page.value = p
  loading.value = true
  try {
    const params = new URLSearchParams({ page: page.value, size: size.value })
    for (const k of ['kind', 'file', 'status', 'q']) {
      if (filter[k]) params.set(k, filter[k])
    }
    const r = await api.get(`/api/projects/${pid}/entries?` + params)
    items.value = r.items
    total.value = r.total
    stats.value = await api.get(`/api/projects/${pid}/stats`)
  } finally {
    loading.value = false
  }
}

function resetFilter() {
  Object.assign(filter, { kind: '', file: '', status: '', q: '' })
  reload(1)
}

const saveTimers = new Map()
function saveEntry(row) {
  clearTimeout(saveTimers.get(row.id))
  saveTimers.set(row.id, setTimeout(async () => {
    try {
      const r = await api.patch(`/api/entries/${row.id}`, {
        translation: row.translation, status: row.status,
      })
      row.status = r.status
      stats.value = await api.get(`/api/projects/${pid}/stats`)
    } catch { /* 已提示 */ }
  }, 250))
}

const STATUS_LABEL = { new: t('未翻'), mt: t('机翻'), done: t('已翻'), reviewed: t('已校对') }

// Ctrl+↑/↓：焦点跳到上一条/下一条译文输入框（到页边界自动翻页；移动时旧行失焦自动保存）
const translationInputs = () =>
  Array.from(document.querySelectorAll('.el-table__body-wrapper textarea'))

function focusInput(el) {
  el.focus()
  el.scrollIntoView({ block: 'center' })
}

async function moveFocus(delta) {
  const inputs = translationInputs()
  if (!inputs.length) return
  const idx = inputs.indexOf(document.activeElement)
  if (idx === -1) {
    focusInput(delta > 0 ? inputs[0] : inputs[inputs.length - 1])
    return
  }
  const next = idx + delta
  if (next >= 0 && next < inputs.length) {
    focusInput(inputs[next])
    return
  }
  // 跨页：下一条→下一页首行；上一条→上一页末行
  const canNext = delta > 0 && page.value * size.value < total.value
  const canPrev = delta < 0 && page.value > 1
  if (!canNext && !canPrev) return
  page.value += delta
  await reload()
  await nextTick()
  const ni = translationInputs()
  if (ni.length) focusInput(delta > 0 ? ni[0] : ni[ni.length - 1])
}

function onGlobalKeydown(e) {
  if (e.ctrlKey && !e.shiftKey && !e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
    e.preventDefault()
    moveFocus(e.key === 'ArrowDown' ? 1 : -1)
  }
}

// Ctrl+Enter 快捷流转（业务上仅允许：未翻→已翻、机翻→已校对；
// 已翻/已校对不回退也不跳级，仅保存译文文本）
async function quickConfirm(row) {
  clearTimeout(saveTimers.get(row.id))
  const text = (row.translation || '').trim()
  if (row.status === 'new' && !text) {
    return ElMessage.warning(t('请先输入译文，再按 Ctrl+Enter 标记「已翻」'))
  }
  if (row.status === 'mt' && !text) {
    return ElMessage.warning(t('译文为空，无法标记「已校对」'))
  }
  const prev = row.status
  const target = { new: 'done', mt: 'reviewed' }[prev] || prev
  try {
    const r = await api.patch(`/api/entries/${row.id}`, {
      translation: row.translation, status: target,
    })
    row.status = r.status
    if (target !== prev) {
      ElMessage.success(t('#{0} 已保存并标记「{1}」', [row.id, STATUS_LABEL[target]]))
    } else {
      ElMessage.info(t('「{0}」不参与快捷键流转，已仅保存译文', [STATUS_LABEL[prev] || prev]))
    }
    stats.value = await api.get(`/api/projects/${pid}/stats`)
  } catch { /* 已提示 */ }
}

async function bulkStatus(status) {
  const r = await api.post('/api/entries/bulk-status', {
    ids: selection.value.map((e) => e.id), status,
  })
  ElMessage.success(t('已更新 {0} 条', [r.updated]))
  reload()
}

async function openEntryDetail(row) {
  detailRow.value = row
  detailOpen.value = true
  detailLoading.value = true
  detailContext.value = null
  detailSuggestions.value = null
  try {
    const [ctx, sug] = await Promise.all([
      api.get(`/api/projects/${pid}/entries/${row.id}/context?radius=2`),
      api.get(`/api/projects/${pid}/entries/${row.id}/suggestions`),
    ])
    detailContext.value = ctx
    detailSuggestions.value = sug
  } catch { /* 已提示 */ } finally {
    detailLoading.value = false
  }
}

function applySuggestion(text, append) {
  const row = detailRow.value
  if (!row || !text) return
  row.translation = append && row.translation
    ? `${row.translation}${row.translation.endsWith('\n') ? '' : ' '}${text}`
    : text
  saveEntry(row)
  ElMessage.success(append ? t('已追加建议并保存') : t('已替换译文并保存'))
}

function openReplace() {
  Object.assign(replaceForm, {
    query: '',
    replacement: '',
    scope: 'filter',
    field: 'translation',
    use_regex: false,
    case_sensitive: true,
    translated_only: false,
  })
  replacePreview.value = null
  showReplace.value = true
}

function replacePayload() {
  const body = {
    query: replaceForm.query,
    replacement: replaceForm.replacement,
    field: replaceForm.field,
    use_regex: replaceForm.use_regex,
    case_sensitive: replaceForm.case_sensitive,
    translated_only: replaceForm.translated_only,
  }
  if (replaceForm.scope === 'page') {
    body.entry_ids = items.value.map((e) => e.id)
  } else if (replaceForm.scope === 'filter') {
    if (filter.kind) body.kind = filter.kind
    if (filter.file) body.file = filter.file
    if (filter.status) body.status = filter.status
    if (filter.q) body.q = filter.q
  }
  return body
}

async function previewReplace() {
  replaceLoading.value = true
  replacePreview.value = null
  try {
    replacePreview.value = await api.post(`/api/projects/${pid}/replace/preview`, replacePayload())
    if (!replacePreview.value.count) ElMessage.info(t('没有匹配的条目'))
  } catch { /* 已提示 */ } finally {
    replaceLoading.value = false
  }
}

async function applyReplace() {
  if (!replacePreview.value?.count) return
  try {
    await ElMessageBox.confirm(
      t('将替换 {0} 条内容，请确认范围和替换值。确定继续？', [replacePreview.value.count]),
      t('确认替换'),
      { type: 'warning' },
    )
  } catch {
    return
  }
  replaceBusy.value = true
  try {
    const r = await api.post(`/api/projects/${pid}/replace`, {
      ...replacePayload(),
      expected_count: replacePreview.value.count,
    })
    ElMessage.success(t('已替换 {0} 条', [r.updated]))
    showReplace.value = false
    await reload()
    overviewRef.value?.reload()
  } catch { /* 已提示 */ } finally {
    replaceBusy.value = false
  }
}

async function startTranslate() {
  const body = selection.value.length
    ? { ids: selection.value.map((e) => e.id) }
    : { only_untranslated: true }
  try {
    let estimate = null
    try {
      estimate = await api.post(`/api/projects/${pid}/translate/estimate`, body)
    } catch { /* 忽略估算失败 */ }
    if (estimate) {
      if (!estimate.entries) {
        const skipped = estimate.skipped ? t('（已按跳过分类排除 {0} 条）', [estimate.skipped]) : ''
        return ElMessage.info(t('没有需要翻译的条目{0}', [skipped]))
      }
      await ElMessageBox.confirm(
        t('将翻译 {0} 条 / {1} 字符，约 {2} 批请求', [estimate.entries, estimate.chars, estimate.batches]) +
          `${estimate.skipped ? t('（另跳过 {0} 条非翻译分类）', [estimate.skipped]) : ''}` +
          t('{0}。继续？', [estimate.fallback_only ? t('；当前未配置 LLM，将使用免费接口') : '']),
        t('批量机翻确认'),
        { type: 'info' },
      )
    }
    const j = await api.post(`/api/projects/${pid}/translate`, body)
    if (!j.total) return ElMessage.info(j.message || t('没有需要翻译的条目'))
    job.value = j
    jobDialog.value = true
    pollJob()
  } catch { /* 取消或已提示 */ }
}

async function retryFailed() {
  try {
    const j = await api.post(`/api/projects/${pid}/translate`, { retry_failed: true })
    if (!j.total) return ElMessage.info(t('没有失败条目可重试'))
    job.value = j
    jobDialog.value = true
    pollJob()
  } catch { /* 已提示 */ }
}

function pollJob() {
  clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    try {
      job.value = await api.get(`/api/projects/${pid}/translate/status`)
      if (!job.value.running) {
        clearInterval(pollTimer)
        reload()
      }
    } catch { /* ignore */ }
  }, 1200)
}

async function stopJob() {
  await api.post(`/api/projects/${pid}/translate/stop`)
}

function closeJob() {
  jobDialog.value = false
  reload()
}

function exportCsv() {
  api.download(`/api/projects/${pid}/export?format=csv`, `project_${pid}.csv`)
}

async function locateEntry(eid) {
  try {
    const r = await api.get(`/api/projects/${pid}/entries/locate/${eid}?size=${size.value}`)
    showQa.value = false
    Object.assign(filter, { kind: '', file: '', status: '', q: '' })
    page.value = r.page
    highlightId.value = eid
    await reload()
    await nextTick()
    const el = document.querySelector('.row-focus')
    if (el && el.scrollIntoView) el.scrollIntoView({ block: 'center' })
  } catch { /* 已提示 */ }
}

async function onRolledBack() {
  await reload()
  overviewRef.value?.reload()
}

async function handleOverviewAction(kind) {
  if (kind === 'configure_llm') {
    router.push('/settings')
    return
  }
  if (kind === 'qa') {
    showQa.value = true
    return
  }
  if (kind === 'review') {
    filter.status = 'mt'
    await reload(1)
    return
  }
  if (kind === 'translate') {
    Object.assign(filter, { status: '', kind: '', file: '', q: '' })
    await reload(1)
    ElMessage.info(t('请在上方点击「机翻全部未翻译」或勾选条目后机翻'))
    return
  }
  if (kind === 'inject') {
    router.push('/')
    ElMessage.info(t('请在项目列表点击「回填」，先预览变更再执行'))
    return
  }
  if (kind === 'extract') {
    try {
      await api.post(`/api/projects/${pid}/extract/start`)
      ElMessage.success(t('已开始提取任务，可在右上角后台任务查看进度'))
      setTimeout(() => {
        overviewRef.value?.reload()
        reload()
      }, 2500)
    } catch { /* 已提示 */ }
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKeydown)
  await Promise.all([loadProject(), loadFilters(), reload()])
  const j = await api.get(`/api/projects/${pid}/translate/status`)
  if (j.running) {
    job.value = j
    jobDialog.value = true
    pollJob()
  }
})
onUnmounted(() => {
  clearInterval(pollTimer)
  window.removeEventListener('keydown', onGlobalKeydown)
})
</script>

<style scoped>
.ellipsis {
  display: inline-block;
  max-width: 190px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.err {
  color: var(--el-color-danger);
}
:deep(.row-done) {
  background: var(--el-color-success-light-9);
}
:deep(.row-focus) {
  background: var(--el-color-warning-light-8) !important;
}
.th-hint {
  vertical-align: middle;
  color: var(--el-text-color-secondary);
  cursor: help;
}
.context-block {
  background: var(--el-fill-color-light);
  border-radius: 6px;
  padding: 8px 10px;
}
.ctx-label {
  margin-top: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.ctx-text {
  white-space: pre-wrap;
  word-break: break-word;
  margin-top: 2px;
}
.suggest-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
  font-size: 13px;
}
.neighbor-item {
  padding: 4px 6px;
  border-left: 2px solid var(--el-border-color-lighter);
  margin-bottom: 4px;
  word-break: break-word;
}
.neighbor-current {
  border-left-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
  font-size: 13px;
}
.path {
  word-break: break-all;
}
</style>
