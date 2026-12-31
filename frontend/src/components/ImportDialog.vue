<template>
  <el-dialog
    :model-value="modelValue"
    :title="$t('导入已有翻译')"
    width="720px"
    append-to-body
    @update:model-value="emit('update:modelValue', $event)"
    @open="onOpen"
  >
    <div class="muted small" style="margin-bottom: 10px">{{ $t('支持 MTool JSON（{"原文":"译文"}）、game_messages.csv、TSV（原文⇥译文）。 MTool 元数据行会自动过滤。') }}</div>

    <el-form label-width="110px">
      <el-form-item :label="$t('游戏内文件')">
        <el-select
          v-model="selectedPath"
          :placeholder="$t('选择检测到的现有翻译文件')"
          style="width: 100%"
          :disabled="!!uploadFile"
          @change="previewPath"
        >
          <el-option
            v-for="c in candidates"
            :key="c.path"
            :label="`${c.path}（${c.kind}，${c.size} bytes）`"
            :value="c.path"
          />
        </el-select>
        <div class="muted small" style="margin-top: 4px">{{ $t('找不到？也可以直接上传文件：') }}<input type="file" accept=".json,.csv,.tsv,.txt" @change="onFileChange" />
        </div>
      </el-form-item>
    </el-form>

    <div v-if="preview" class="preview-box">
      <div>{{ $t('文件') }}<b>{{ preview.file }}</b>（{{ preview.kind }}）：
        {{ $t('有效条目') }} <b>{{ preview.summary.valid }}</b> / {{ preview.summary.total }}
        <span v-if="preview.summary.skipped" class="muted">{{ $t('（过滤 {0} 条）', { 0: preview.summary.skipped }) }}</span>
      </div>
      <div class="muted small" style="margin-top: 4px">{{ $t('精确匹配项目条目') }}<b>{{ preview.preview.matched_entries }}</b>{{ $t('条 · 未匹配片段') }}<b>{{ preview.preview.unmatched_fragments }}</b>{{ $t('条 · 将更新') }}<b>{{ preview.preview.would_update }}</b> · {{ $t('已相同') }} {{ preview.preview.unchanged }} ·
        {{ $t('受保护（已翻/已校对）') }} {{ preview.preview.protected }}
      </div>
    </div>

    <el-empty v-else-if="!loading" :description="$t('请选择游戏内文件或上传文件')" :image-size="60" />

    <el-form v-if="preview" label-width="110px" style="margin-top: 8px">
      <el-form-item :label="$t('导入目标')">
        <el-radio-group v-model="target">
          <el-radio value="db">{{ $t('项目条目（精确匹配）') }}</el-radio>
          <el-radio value="csv" :disabled="!isRpgmaker">{{ $t('游戏 game_messages.csv') }}</el-radio>
          <el-radio value="both" :disabled="!isRpgmaker">{{ $t('两者') }}</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item :label="$t('覆盖已校对')">
        <el-switch v-model="overwrite" />
        <span class="muted small" style="margin-left: 8px">{{ $t('默认保护 done / reviewed 状态的条目') }}</span>
      </el-form-item>
    </el-form>

    <pre v-if="resultLog" class="result-log">{{ resultLog }}</pre>

    <template #footer>
      <el-button @click="close">{{ $t('关闭') }}</el-button>
      <el-button type="primary" :loading="busy" :disabled="!preview" @click="doApply">{{ $t('应用导入') }}</el-button>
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
  engine: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'done'])

const candidates = ref([])
const selectedPath = ref('')
const uploadFile = ref(null)
const preview = ref(null)
const target = ref('db')
const overwrite = ref(false)
const loading = ref(false)
const busy = ref(false)
const resultLog = ref('')

const isRpgmaker = computed(() => (props.engine || '').startsWith('rpgmaker'))

async function onOpen() {
  candidates.value = []
  selectedPath.value = ''
  uploadFile.value = null
  preview.value = null
  resultLog.value = ''
  target.value = isRpgmaker.value ? 'both' : 'db'
  overwrite.value = false
  if (!props.projectId) return
  try {
    const r = await api.get(`/api/projects/${props.projectId}/import/candidates`)
    candidates.value = r.candidates || []
    if (candidates.value.length) {
      selectedPath.value = candidates.value[0].path
      await previewPath()
    }
  } catch { /* 已提示 */ }
}

async function previewPath() {
  if (!selectedPath.value) return
  uploadFile.value = null
  loading.value = true
  preview.value = null
  resultLog.value = ''
  try {
    preview.value = await api.post(`/api/projects/${props.projectId}/import/preview`, {
      path: selectedPath.value,
    })
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

async function onFileChange(ev) {
  const file = ev.target.files?.[0]
  if (!file) return
  uploadFile.value = file
  selectedPath.value = ''
  loading.value = true
  preview.value = null
  resultLog.value = ''
  try {
    const fd = new FormData()
    fd.append('file', file)
    preview.value = await api.upload(`/api/projects/${props.projectId}/import/preview-upload`, fd)
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

async function doApply() {
  busy.value = true
  try {
    let r
    if (uploadFile.value) {
      const fd = new FormData()
      fd.append('file', uploadFile.value)
      fd.append('target', target.value)
      fd.append('overwrite', overwrite.value ? 'true' : 'false')
      fd.append('dry_run', 'false')
      fd.append('lang_column', 'zh_TW')
      r = await api.upload(`/api/projects/${props.projectId}/import/apply-upload`, fd)
    } else {
      r = await api.post(`/api/projects/${props.projectId}/import/apply`, {
        path: selectedPath.value,
        target: target.value,
        overwrite: overwrite.value,
        dry_run: false,
        lang_column: 'zh_TW',
      })
    }
    resultLog.value = JSON.stringify(r, null, 2)
    ElMessage.success(t('导入完成'))
    emit('done', r)
  } catch { /* 已提示 */ } finally {
    busy.value = false
  }
}

function close() {
  emit('update:modelValue', false)
}
</script>

<style scoped>
.preview-box {
  padding: 10px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
  font-size: 13px;
}
.result-log {
  max-height: 220px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 12px;
  background: var(--el-fill-color-light);
  padding: 8px;
  border-radius: 4px;
}
</style>
