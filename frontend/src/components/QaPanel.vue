<template>
  <el-drawer
    :model-value="modelValue"
    :title="$t('翻译质量检查（QA）')"
    size="820px"
    append-to-body
    @update:model-value="$emit('update:modelValue', $event)"
    @open="reload(0)"
  >
    <div class="qa-toolbar">
      <el-select v-model="category" :placeholder="$t('全部分类')" clearable size="small" style="width: 190px"
                 @change="reload(0)">
        <el-option v-for="(label, key) in labels" :key="key" :value="key" :label="label" />
      </el-select>
      <el-select v-model="severity" :placeholder="$t('全部级别')" clearable size="small" style="width: 130px"
                 @change="reload(0)">
        <el-option :label="$t('错误')" value="error" />
        <el-option :label="$t('警告')" value="warning" />
        <el-option :label="$t('提示')" value="info" />
      </el-select>
      <el-checkbox v-model="includeSkipped" size="small" @change="reload(0)">{{ $t('包含脚本/注释等非玩家可见分类') }}</el-checkbox>
      <el-checkbox v-model="includeUntranslated" size="small" @change="reload(0)">{{ $t('包含未翻译条目') }}</el-checkbox>
      <el-button size="small" :loading="loading" @click="reload(offset)">{{ $t('刷新') }}</el-button>
      <el-button size="small" @click="exportCsv">{{ $t('导出 CSV') }}</el-button>
    </div>

    <div v-if="summary" class="qa-summary">
      <el-tag type="info">{{ $t('问题 {0} · 全部 {1}', { 0: summary.total, 1: summary.all_total }) }}</el-tag>
      <el-tag type="danger">{{ $t('错误 {0}', { 0: summary.by_severity?.error || 0 }) }}</el-tag>
      <el-tag type="warning">{{ $t('警告 {0}', { 0: summary.by_severity?.warning || 0 }) }}</el-tag>
      <el-tag>{{ $t('提示 {0}', { 0: summary.by_severity?.info || 0 }) }}</el-tag>
      <span v-if="summary.untranslated" class="muted small">{{ $t('未翻译 {0} 条', { 0: summary.untranslated }) }}</span>
    </div>

    <el-table :data="items" size="small" border v-loading="loading" max-height="calc(100vh - 220px)">
      <el-table-column :label="$t('级别')" width="76">
        <template #default="{ row }">
          <el-tag size="small" :type="severityType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="category_label" :label="$t('分类')" width="130" />
      <el-table-column :label="$t('位置')" width="190">
        <template #default="{ row }">
          <div class="path small">{{ row.file }}</div>
          <div class="muted small path">{{ row.json_path }}</div>
        </template>
      </el-table-column>
      <el-table-column prop="source" :label="$t('原文')" min-width="170" show-overflow-tooltip />
      <el-table-column prop="translation" :label="$t('译文')" min-width="170" show-overflow-tooltip />
      <el-table-column :label="$t('说明')" min-width="160">
        <template #default="{ row }">
          <div>{{ row.message }}</div>
          <div v-if="row.detail" class="muted small">{{ row.detail }}</div>
        </template>
      </el-table-column>
      <el-table-column :label="$t('操作')" width="70" fixed="right">
        <template #default="{ row }">
          <el-button size="small" text type="primary" @click="$emit('locate', row.entry_id)">{{ $t('定位') }}</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty :description="$t('没有发现质量问题')" :image-size="60" />
      </template>
    </el-table>

    <el-pagination
      v-if="total > limit"
      class="qa-pager"
      layout="total, prev, pager, next"
      :total="total"
      :page-size="limit"
      :current-page="Math.floor(offset / limit) + 1"
      @current-change="(p) => reload((p - 1) * limit)"
    />
  </el-drawer>
</template>

<script setup>
import { t } from '../i18n'

import { computed, ref, watch } from 'vue'
import { api } from '../api'

const props = defineProps({
  modelValue: Boolean,
  projectId: { type: Number, required: true },
})
const emit = defineEmits(['update:modelValue', 'locate'])

const category = ref('')
const severity = ref('')
const includeSkipped = ref(false)
const includeUntranslated = ref(false)
const loading = ref(false)
const summary = ref(null)
const items = ref([])
const total = ref(0)
const offset = ref(0)
const limit = 100
const labels = ref({})

function severityLabel(s) {
  return { error: t('错误'), warning: t('警告'), info: t('提示') }[s] || s
}
function severityType(s) {
  return { error: 'danger', warning: 'warning', info: 'info' }[s] || 'info'
}

function query(extra = {}) {
  const p = new URLSearchParams()
  if (category.value) p.set('category', category.value)
  if (severity.value) p.set('severity', severity.value)
  p.set('include_skipped', includeSkipped.value ? 'true' : 'false')
  p.set('include_untranslated', includeUntranslated.value ? 'true' : 'false')
  for (const [k, v] of Object.entries(extra)) p.set(k, String(v))
  return p.toString()
}

async function reload(start = 0) {
  if (!props.projectId) return
  offset.value = Math.max(0, Number(start) || 0)
  loading.value = true
  try {
    const r = await api.get(
      `/api/projects/${props.projectId}/qa?${query({ limit, offset: offset.value })}`)
    summary.value = r.summary
    labels.value = r.summary?.category_labels || {}
    items.value = r.items || []
    total.value = r.total || 0
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

function exportCsv() {
  const url = `/api/projects/${props.projectId}/qa/export?${query()}`
  api.download(url, `project_${props.projectId}_qa.csv`)
}

watch(() => props.modelValue, (open) => {
  if (open) reload(0)
})
</script>

<style scoped>
.qa-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.qa-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.qa-pager {
  margin-top: 10px;
  justify-content: flex-end;
}
.path {
  word-break: break-all;
}
</style>
