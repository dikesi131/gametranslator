<template>
  <div>
    <div class="page-head">
      <h2>{{ $t('术语表') }}</h2>
      <div style="display: flex; gap: 8px">
        <el-select v-model="scope" style="width: 200px" @change="load">
          <el-option :label="$t('全局术语')" :value="0" />
          <el-option v-for="p in projects" :key="p.id" :label="$t('项目: {0}', { 0: p.name })" :value="p.id" />
        </el-select>
        <el-button :loading="importing" @click="openImport">
          <el-icon><Upload /></el-icon>{{ $t('批量导入') }}</el-button>
        <el-button @click="showHelp = true">
          <el-icon><QuestionFilled /></el-icon>{{ $t('导入格式说明') }}</el-button>
        <el-button type="primary" @click="openEdit(null)">
          <el-icon><Plus /></el-icon>{{ $t('添加术语') }}</el-button>
        <input ref="fileInput" type="file" accept=".json,.csv" style="display: none" @change="importFile" />
      </div>
    </div>

    <el-alert type="info" :closable="false" class="mb"
              :title="$t('批量机翻时自动注入「全局 + 当前项目」术语到提示词，保证译名统一。支持批量导入 JSON / CSV 术语文件，格式示例与模板下载见「导入格式说明」按钮')" />

    <el-table :data="rows" border stripe v-loading="loading">
      <el-table-column prop="term" :label="$t('原文术语')" min-width="160" />
      <el-table-column prop="translation" :label="$t('固定译名')" min-width="160" />
      <el-table-column prop="note" :label="$t('备注')" min-width="180" />
      <el-table-column :label="$t('范围')" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.project_id ? 'warning' : 'info'">
            {{ row.project_id ? $t('项目') : $t('全局') }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t('操作')" width="150">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">{{ $t('编辑') }}</el-button>
          <el-button size="small" type="danger" plain @click="remove(row)">{{ $t('删除') }}</el-button>
        </template>
      </el-table-column>
      <template #empty><el-empty :description="$t('暂无术语')" /></template>
    </el-table>

    <el-dialog v-model="showEdit" :title="editing?.id ? $t('编辑术语') : $t('添加术语')" width="480px">
      <el-form label-width="80px">
        <el-form-item :label="$t('原文')">
          <el-input v-model="form.term" :placeholder="$t('如：ハロルド')" />
        </el-form-item>
        <el-form-item :label="$t('译名')">
          <el-input v-model="form.translation" :placeholder="$t('如：哈罗德')" />
        </el-form-item>
        <el-form-item :label="$t('备注')">
          <el-input v-model="form.note" :placeholder="$t('可选：词性、出处、注意事项')" />
        </el-form-item>
        <el-form-item :label="$t('范围')">
          <el-radio-group v-model="form.project_id" :disabled="!!editing?.id">
            <el-radio :value="0">{{ $t('全局') }}</el-radio>
            <el-radio v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showEdit = false">{{ $t('取消') }}</el-button>
        <el-button type="primary" @click="save">{{ $t('保存') }}</el-button>
      </template>
    </el-dialog>

    <!-- 导入格式说明 -->
    <el-dialog v-model="showHelp" :title="$t('批量导入格式说明')" width="660px">
      <p class="muted small">{{ $t('支持 UTF-8 编码的') }}<b>.json</b>{{ $t('或') }}<b>.csv</b>{{ $t('文件，以下三种格式任选其一（可下载模板修改后导入）：') }}</p>

      <p class="fmt-title"><b>{{ $t('① JSON 字典') }}</b>{{ $t('（MTool 风格：原文 → 译文，MTool 的翻译缓存文件可直接导入）') }}</p>
      <pre class="fmt">{
  "ハロルド": "哈罗德",
  "ポーション": "药水"
}</pre>

      <p class="fmt-title"><b>{{ $t('② JSON 数组') }}</b>{{ $t('（可带备注，与本工具导出格式互通）') }}</p>
      <pre class="fmt">[
  { "term": "ハロルド", "translation": "哈罗德", "note": "主角" },
  { "term": "ポーション", "translation": "药水", "note": "" }
]</pre>

      <p class="fmt-title"><b>③ CSV</b>{{ $t('（列顺序：术语,译名,备注；备注列可省略）') }}</p>
      <pre class="fmt">{{ $t('term,translation,note ハロルド,哈罗德,主角 ポーション,药水,') }}</pre>

      <el-alert type="warning" :closable="false">
        <ul class="tips">
          <li>{{ $t('导入范围 = 页面左上角当前选择（全局术语 / 某个项目）') }}</li>
          <li>{{ $t('同一作用域内术语唯一：导入的术语已存在且译文不同时，会弹出') }}<b>{{ $t('冲突裁决') }}</b>{{ $t('窗口，由你选择保留哪个译文（未裁决的冲突术语将被跳过，不会写入）；导入译文为空则保留原值') }}</li>
          <li>{{ $t('CSV 兼容 UTF-8 BOM（Excel「另存为 CSV UTF-8」可直接导入）；首行若是表头，第一列须为 term / 原文 / source 之一，否则整行视为数据') }}</li>
          <li>{{ $t('JSON 数组也支持') }}<code>{{ $t('["原文", "译文", "备注?"]') }}</code>{{ $t('的二元/三元数组写法') }}</li>
        </ul>
      </el-alert>

      <template #footer>
        <span style="float: left">
          <el-button size="small" @click="downloadTemplate('csv')">
            <el-icon><Download /></el-icon>{{ $t('CSV 模板') }}</el-button>
          <el-button size="small" @click="downloadTemplate('json')">
            <el-icon><Download /></el-icon>{{ $t('JSON 模板') }}</el-button>
        </span>
        <el-button type="primary" @click="showHelp = false">{{ $t('知道了') }}</el-button>
      </template>
    </el-dialog>

    <!-- 导入冲突裁决 -->
    <el-dialog v-model="showConflicts" :title="$t('术语冲突：请选择保留的译文')" width="780px">
      <el-alert type="warning" :closable="false" class="mb"
                :title="$t('检测到 {0} 个术语在同一作用域内有不同译文（与现有术语冲突，或文件内重复定义）。请为每个术语选择最终保留的译文；未选择的将被跳过、不写入。', { 0: conflicts.length })" />
      <div class="mb">
        <el-button size="small" @click="chooseAll('existing')">{{ $t('全部保留现有') }}</el-button>
        <el-button size="small" @click="chooseAll('file')">{{ $t('全部使用导入') }}</el-button>
        <span class="muted small" style="margin-left: 8px">
          {{ $t('其余 {0} 个新术语将正常导入，{1} 条无变化', { 0: conflictSummary?.new || 0, 1: conflictSummary?.unchanged || 0 }) }}
        </span>
      </div>
      <el-table :data="conflicts" border size="small" max-height="420">
        <el-table-column prop="term" :label="$t('术语')" width="150" show-overflow-tooltip />
        <el-table-column :label="$t('现有译文')" width="180">
          <template #default="{ row }">
            <template v-if="row.existing">
              {{ row.existing.translation }}
              <span v-if="row.existing.note" class="muted small">（{{ row.existing.note }}）</span>
            </template>
            <span v-else class="muted small">{{ $t('新术语（文件内多个译法）') }}</span>
          </template>
        </el-table-column>
        <el-table-column :label="$t('选择保留')" min-width="280">
          <template #default="{ row }">
            <el-radio-group v-model="row.choice">
              <el-radio v-for="opt in row.options" :key="opt.from + '|' + opt.translation"
                        :value="opt.translation">
                {{ opt.translation }}
                <el-tag size="small" :type="opt.from === 'existing' ? 'info' : 'success'"
                        style="margin-left: 4px">
                  {{ opt.from === 'existing' ? $t('现有') : $t('导入') }}
                </el-tag>
              </el-radio>
            </el-radio-group>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="showConflicts = false">{{ $t('取消') }}</el-button>
        <el-button type="primary" :loading="importing" @click="applyConflicts">{{ $t('确认并导入') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { t } from '../i18n'

import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'
import { api } from '../api'

const projects = ref([])
const scope = ref(0)
const rows = ref([])
const loading = ref(false)
const showEdit = ref(false)
const editing = ref(null)
const form = ref({ term: '', translation: '', note: '', project_id: 0 })

async function load() {
  loading.value = true
  try {
    rows.value = await api.get(`/api/glossary?project_id=${scope.value}`)
  } finally {
    loading.value = false
  }
}

function openEdit(row) {
  editing.value = row
  form.value = row
    ? { ...row }
    : { term: '', translation: '', note: '', project_id: scope.value }
  showEdit.value = true
}

async function save() {
  if (!form.value.term.trim()) return ElMessage.warning(t('请填写原文术语'))
  if (editing.value?.id) {
    await api.put(`/api/glossary/${editing.value.id}`, form.value)
  } else {
    await api.post('/api/glossary', form.value)
  }
  showEdit.value = false
  ElMessage.success(t('已保存'))
  load()
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(t('删除术语「{0}」？', [row.term]), t('确认'), { type: 'warning' })
  } catch {
    return
  }
  await api.del(`/api/glossary/${row.id}`)
  ElMessage.success(t('已删除'))
  load()
}

onMounted(async () => {
  projects.value = await api.get('/api/projects')
  load()
})

// ---- 批量导入（两阶段：预检冲突 → 用户裁决 → 提交） ----
const importing = ref(false)
const fileInput = ref(null)
const showHelp = ref(false)
const showConflicts = ref(false)
const pendingFile = ref(null)
const conflicts = ref([])
const conflictSummary = ref(null)

function openImport() {
  fileInput.value.value = ''
  fileInput.value.click()
}

function buildFd(resolutions) {
  const fd = new FormData()
  fd.append('file', pendingFile.value)
  fd.append('project_id', String(scope.value))
  if (resolutions) fd.append('resolutions', JSON.stringify(resolutions))
  return fd
}

function showResult(r) {
  const parts = [t('共 {0} 个术语：新增 {1}，更新 {2}，未变化 {3}', [r.total, r.imported, r.updated, r.unchanged])]
  if (r.resolved_conflicts) parts.push(t('冲突已按选择处理 {0}', [r.resolved_conflicts]))
  if (r.skipped_conflicts) parts.push(t('冲突未处理被跳过 {0}', [r.skipped_conflicts]))
  ElNotification({
    title: t('导入完成'),
    message: parts.join('；'),
    type: r.skipped_conflicts ? 'warning' : 'success',
    duration: 6000,
  })
}

function buildConflictRows(pv) {
  return pv.conflicts.map((cf) => {
    const options = []
    const seen = new Set()
    if (cf.existing && cf.existing.translation) {
      options.push({ from: 'existing', translation: cf.existing.translation, note: cf.existing.note })
      seen.add(cf.existing.translation)
    }
    for (const v of cf.variants) {
      if (v.translation && !seen.has(v.translation)) {
        seen.add(v.translation)
        options.push({ from: 'file', translation: v.translation, note: v.note })
      }
    }
    return { term: cf.term, existing: cf.existing, options, choice: options[0]?.translation || '' }
  })
}

async function importFile(ev) {
  const f = ev.target.files?.[0]
  if (!f) return
  pendingFile.value = f
  importing.value = true
  try {
    const pv = await api.upload('/api/glossary/import/preview', buildFd())
    if (!pv.conflicts.length) {
      showResult(await api.upload('/api/glossary/import', buildFd()))
      load()
      return
    }
    conflictSummary.value = pv
    conflicts.value = buildConflictRows(pv)
    showConflicts.value = true
  } catch { /* 已提示 */ } finally {
    importing.value = false
  }
}

function chooseAll(from) {
  for (const row of conflicts.value) {
    const opt = row.options.find((o) => o.from === from) || row.options[0]
    if (opt) row.choice = opt.translation
  }
}

async function applyConflicts() {
  const resolutions = {}
  for (const row of conflicts.value) {
    if (row.choice) resolutions[row.term] = row.choice
  }
  importing.value = true
  try {
    showResult(await api.upload('/api/glossary/import', buildFd(resolutions)))
    showConflicts.value = false
    load()
  } catch { /* 已提示 */ } finally {
    importing.value = false
  }
}

// ---- 模板下载（前端生成，无需后端） ----
function downloadTemplate(kind) {
  let content, filename, mime
  if (kind === 'csv') {
    content = t('\\ufeffterm,translation,note\nハロルド,哈罗德,示例行：导入前请替换为自己的术语\nポーション,药水,\n')
    filename = 'glossary_template.csv'
    mime = 'text/csv;charset=utf-8'
  } else {
    content = JSON.stringify(
      [
        { term: 'ハロルド', translation: t('哈罗德'), note: t('示例行：导入前请替换为自己的术语') },
        { term: 'ポーション', translation: t('药水'), note: '' },
      ],
      null,
      2,
    )
    filename = 'glossary_template.json'
    mime = 'application/json;charset=utf-8'
  }
  const blob = new Blob([content], { type: mime })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}
</script>

<style scoped>
.fmt-title {
  margin: 0 0 4px;
  font-size: 13px;
}
.fmt {
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 4px;
  padding: 8px 12px;
  font-size: 12.5px;
  line-height: 1.7;
  overflow-x: auto;
  margin: 0 0 14px;
  font-family: Consolas, 'Courier New', monospace;
}
.tips {
  margin: 0;
  padding-left: 18px;
  line-height: 1.8;
}
</style>
