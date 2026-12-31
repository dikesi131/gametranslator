<template>
  <el-dialog
    :model-value="modelValue"
    :title="$t('说话人名字')"
    width="760px"
    append-to-body
    @update:model-value="emit('update:modelValue', $event)"
    @open="load"
  >
    <div class="muted small" style="margin-bottom: 8px">{{ $t('扫描 MV 的') }}<code>{{ $t('\\N&lt;名字&gt;') }}</code>{{ $t('标签和 MZ Show Text 的说话人名； 缺失名字填写译文后可直接合并到 game_messages.csv。') }}</div>

    <div style="margin-bottom: 8px">
      <el-checkbox v-model="onlyMissing">{{ $t('只看缺失') }}</el-checkbox>
      <span class="muted small" style="margin-left: 10px">
        {{ $t('共 {0} 个名字，缺失 {1} 个', { 0: rows.length, 1: missingCount }) }}
      </span>
    </div>

    <el-table :data="shownRows" v-loading="loading" border size="small" max-height="380">
      <el-table-column prop="name" :label="$t('名字')" min-width="140" />
      <el-table-column prop="count" :label="$t('次数')" width="70" />
      <el-table-column :label="$t('译文')" min-width="220">
        <template #default="{ row }">
          <el-input v-model="row.translation" size="small" :placeholder="$t('填写中文译文')" />
        </template>
      </el-table-column>
      <el-table-column prop="source" :label="$t('来源')" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.source" size="small" type="success">{{ row.source }}</el-tag>
          <el-tag v-else size="small" type="warning">{{ $t('缺失') }}</el-tag>
        </template>
      </el-table-column>
    </el-table>

    <pre v-if="resultLog" class="result-log">{{ resultLog }}</pre>

    <template #footer>
      <el-button @click="close">{{ $t('关闭') }}</el-button>
      <el-button type="primary" :loading="busy" :disabled="!rows.length" @click="apply">{{ $t('合并到 CSV') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { t } from '../i18n'

import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const props = defineProps({
  modelValue: Boolean,
  projectId: { type: Number, default: 0 },
})
const emit = defineEmits(['update:modelValue', 'done'])

const rows = ref([])
const onlyMissing = ref(false)
const loading = ref(false)
const busy = ref(false)
const resultLog = ref('')

const missingCount = computed(() => rows.value.filter((r) => !r.translation).length)
const shownRows = computed(() =>
  onlyMissing.value ? rows.value.filter((r) => !r.translation) : rows.value)

async function load() {
  rows.value = []
  resultLog.value = ''
  if (!props.projectId) return
  loading.value = true
  try {
    const r = await api.get(`/api/projects/${props.projectId}/names`)
    rows.value = (r.names || []).map((x) => ({ ...x }))
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

async function apply() {
  const names = {}
  for (const row of rows.value) {
    if (row.translation && row.translation.trim()) {
      names[row.name] = row.translation.trim()
    }
  }
  if (!Object.keys(names).length) {
    return ElMessage.warning(t('没有可写入的名字译文'))
  }
  busy.value = true
  try {
    const r = await api.post(`/api/projects/${props.projectId}/names/apply`, {
      names,
      lang_column: 'zh_TW',
      dry_run: false,
    })
    resultLog.value = JSON.stringify(r, null, 2)
    ElMessage.success(t('名字已合并到 CSV'))
    emit('done', r)
    await load()
  } catch { /* 已提示 */ } finally {
    busy.value = false
  }
}

function close() {
  emit('update:modelValue', false)
}
</script>

<style scoped>
.result-log {
  max-height: 160px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 12px;
  background: var(--el-fill-color-light);
  padding: 8px;
  border-radius: 4px;
  margin-top: 8px;
}
</style>
