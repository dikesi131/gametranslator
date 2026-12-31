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
          <el-statistic title="总条目" :value="stats.total || 0" />
          <el-statistic title="已翻译" :value="stats.translated || 0" />
          <el-statistic title="机翻待校" :value="stats.by_status?.mt || 0" />
          <el-statistic title="已校对" :value="stats.by_status?.reviewed || 0" />
          <div class="progress-wrap">
            <div class="muted small mb">按字符进度</div>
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
        <el-select v-model="filter.file" placeholder="文件" clearable filterable style="width: 190px" @change="reload(1)">
          <el-option v-for="f in files" :key="f" :label="f" :value="f" />
        </el-select>
        <el-select v-model="filter.status" placeholder="状态" clearable style="width: 120px" @change="reload(1)">
          <el-option label="未翻" value="new" />
          <el-option label="机翻" value="mt" />
          <el-option label="已翻" value="done" />
          <el-option label="已校对" value="reviewed" />
        </el-select>
        <el-input v-model="filter.q" placeholder="搜索原文/译文…" clearable style="width: 200px"
                  @keyup.enter="reload(1)" @clear="reload(1)" />
        <el-button type="primary" @click="reload(1)">查询</el-button>
        <el-button @click="resetFilter">重置</el-button>
        <div class="spacer" />
        <el-button type="warning" :disabled="job?.running" @click="startTranslate">
          <el-icon><MagicStick /></el-icon>
          {{ selection.length ? `机翻选中 ${selection.length} 条` : '机翻全部未翻译' }}
        </el-button>
        <el-dropdown :disabled="!selection.length" @command="bulkStatus">
          <el-button>标记选中<el-icon><ArrowDown /></el-icon></el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="done">已翻</el-dropdown-item>
              <el-dropdown-item command="reviewed">已校对</el-dropdown-item>
              <el-dropdown-item command="new">未翻（清除状态）</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button @click="showQa = true">质量检查</el-button>
        <el-button @click="showInjectHistory = true">回填记录</el-button>
        <el-button @click="exportCsv">导出 CSV</el-button>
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
        <el-table-column label="位置 / 上下文" width="210">
          <template #default="{ row }">
            <el-tooltip placement="top" :content="`${row.file}\n${row.json_path}\n${ctxText(row)}`">
              <span class="muted small ellipsis">{{ row.file }}<br />{{ ctxShort(row) }}</span>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="原文" min-width="250">
          <template #default="{ row }"><div class="cell-text">{{ row.source }}</div></template>
        </el-table-column>
        <el-table-column label="译文" min-width="250">
          <template #header>
            译文
            <el-tooltip placement="top"
                        content="Ctrl+Enter：未翻→已翻（需已输入译文）；机翻→已校对。已翻/已校对状态仅保存文本，不再流转。Ctrl+↑/↓：跳到上一条/下一条（页边界自动翻页）">
              <el-icon class="th-hint"><QuestionFilled /></el-icon>
            </el-tooltip>
          </template>
          <template #default="{ row }">
            <el-input v-model="row.translation" type="textarea" :autosize="{ minRows: 1, maxRows: 6 }"
                      @blur="saveEntry(row)" @keydown.ctrl.enter.prevent="quickConfirm(row)"
                      placeholder="点击输入译文，失焦自动保存；Ctrl+Enter 保存并流转；Ctrl+↑/↓ 切换上/下一条" />
          </template>
        </el-table-column>
        <el-table-column label="状态" width="106">
          <template #default="{ row }">
            <el-select v-model="row.status" size="small" @change="saveEntry(row)">
              <el-option label="未翻" value="new" />
              <el-option label="机翻" value="mt" />
              <el-option label="已翻" value="done" />
              <el-option label="已校对" value="reviewed" />
            </el-select>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination class="pager" layout="total, sizes, prev, pager, next, jumper"
                     :total="total" v-model:current-page="page" v-model:page-size="size"
                     :page-sizes="[50, 100, 200, 500]"
                     @current-change="reload()" @size-change="reload(1)" />
    </el-card>

    <!-- 机翻进度 -->
    <el-dialog v-model="jobDialog" title="批量机翻" width="440px" :close-on-click-modal="false"
               :close-on-press-escape="!job?.running" :show-close="!job?.running">
      <el-progress :percentage="jobPct" :stroke-width="20" text-inside
                   :status="job?.error ? 'exception' : job?.running ? '' : 'success'" />
      <p>
        已完成 {{ job?.done || 0 }} / {{ job?.total || 0 }}
        <span v-if="job?.tm_hits">（记忆命中 {{ job.tm_hits }}）</span>
        <span v-if="job?.failed" class="err">，失败 {{ job.failed }}</span>
      </p>
      <p v-if="job?.fallback_done || job?.fallback_failed" class="muted small">
        免费接口降级：成功 {{ job.fallback_done || 0 }} 条
        <span v-if="job?.fallback_failed" class="err">，失败 {{ job.fallback_failed }}</span>
        <span v-if="job?.fallback_only">（未配置 LLM，全部走免费接口）</span>
      </p>
      <p v-if="job?.skipped" class="muted small">已按「设置 → 机翻跳过分类」排除 {{ job.skipped }} 条（不消耗额度）</p>
      <p v-if="job?.last_error" class="err small">最近错误: {{ job.last_error }}</p>
      <p v-if="job?.error" class="err small">任务错误: {{ job.error }}</p>
      <template #footer>
        <el-button v-if="job?.running" type="danger" @click="stopJob">停止</el-button>
        <el-button v-else type="primary" @click="closeJob">完成</el-button>
      </template>
    </el-dialog>

    <QaPanel v-model="showQa" :project-id="pid" @locate="locateEntry" />
    <InjectHistoryDialog v-model="showInjectHistory" :project-id="pid" @rolled-back="onRolledBack" />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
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
  if (c.lines > 1) parts.push(`${c.lines}行`)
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

const STATUS_LABEL = { new: '未翻', mt: '机翻', done: '已翻', reviewed: '已校对' }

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
    return ElMessage.warning('请先输入译文，再按 Ctrl+Enter 标记「已翻」')
  }
  if (row.status === 'mt' && !text) {
    return ElMessage.warning('译文为空，无法标记「已校对」')
  }
  const prev = row.status
  const target = { new: 'done', mt: 'reviewed' }[prev] || prev
  try {
    const r = await api.patch(`/api/entries/${row.id}`, {
      translation: row.translation, status: target,
    })
    row.status = r.status
    if (target !== prev) {
      ElMessage.success(`#${row.id} 已保存并标记「${STATUS_LABEL[target]}」`)
    } else {
      ElMessage.info(`「${STATUS_LABEL[prev] || prev}」不参与快捷键流转，已仅保存译文`)
    }
    stats.value = await api.get(`/api/projects/${pid}/stats`)
  } catch { /* 已提示 */ }
}

async function bulkStatus(status) {
  const r = await api.post('/api/entries/bulk-status', {
    ids: selection.value.map((e) => e.id), status,
  })
  ElMessage.success(`已更新 ${r.updated} 条`)
  reload()
}

async function startTranslate() {
  const body = selection.value.length
    ? { ids: selection.value.map((e) => e.id) }
    : { only_untranslated: true }
  try {
    const j = await api.post(`/api/projects/${pid}/translate`, body)
    if (!j.total) return ElMessage.info('没有需要翻译的条目')
    job.value = j
    jobDialog.value = true
    pollJob()
  } catch { /* 已提示（含未配置 LLM 的错误） */ }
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
  window.open(api.authUrl(`/api/projects/${pid}/export?format=csv`), '_blank')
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
    ElMessage.info('请在上方点击「机翻全部未翻译」或勾选条目后机翻')
    return
  }
  if (kind === 'inject') {
    router.push('/')
    ElMessage.info('请在项目列表点击「回填」，先预览变更再执行')
    return
  }
  if (kind === 'extract') {
    try {
      await api.post(`/api/projects/${pid}/extract/start`)
      ElMessage.success('已开始提取任务，可在右上角后台任务查看进度')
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
</style>
