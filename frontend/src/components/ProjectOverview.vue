<template>
  <el-card shadow="never" class="overview-card" v-loading="loading">
    <template #header>
      <div class="overview-head">
        <b>{{ $t('overview.title') }}</b>
        <el-button size="small" text :loading="loading" @click="load">{{ $t('刷新') }}</el-button>
      </div>
    </template>

    <div v-if="data" class="overview-body">
      <div class="step-grid">
        <div class="step-box" :class="{ done: data.stats?.total > 0 }">
          <div class="step-title">{{ $t('overview.step.extract') }}</div>
          <div class="muted small">{{ $t('共 {0} 条文本', { 0: data.stats?.total || 0 }) }}</div>
          <el-button size="small" text type="primary" @click="$emit('action', 'extract')">{{ $t('重新提取') }}</el-button>
        </div>
        <div class="step-box" :class="{ done: data.stats?.total && data.stats?.translated >= data.stats?.total }">
          <div class="step-title">{{ $t('overview.step.translate') }}</div>
          <div class="muted small">
            {{ $t('已译 {0} / {1}', { 0: data.stats?.translated || 0, 1: data.stats?.total || 0 }) }}
            · {{ $t('机翻待校 {0}', { 0: data.stats?.by_status?.mt || 0 }) }}
          </div>
          <div class="muted small">{{ $t('字符进度 {0}%', { 0: charPct }) }}</div>
          <el-button size="small" text type="primary" @click="$emit('action', 'translate')">{{ $t('去翻译') }}</el-button>
        </div>
        <div class="step-box" :class="{ done: !data.stats?.by_status?.mt && data.stats?.translated >= data.stats?.total && data.stats?.total > 0 }">
          <div class="step-title">{{ $t('overview.step.review') }}</div>
          <div class="muted small">{{ $t('已翻 {0} · 已校对 {1}', { 0: data.stats?.by_status?.done || 0, 1: data.stats?.by_status?.reviewed || 0 }) }}</div>
          <el-button size="small" text type="primary" @click="$emit('action', 'review')">{{ $t('查看机翻') }}</el-button>
        </div>
        <div class="step-box" :class="{ done: data.qa_summary?.total === 0 }">
          <div class="step-title">{{ $t('overview.step.qa') }}</div>
          <div class="muted small">
            {{ $t('{0} 个问题', { 0: data.qa_summary?.total || 0 }) }}
            <template v-if="data.qa_summary?.by_severity?.error"> · {{ $t('错误 {0}', { 0: data.qa_summary.by_severity.error }) }}</template>
          </div>
          <el-button size="small" text type="primary" @click="$emit('action', 'qa')">{{ $t('打开 QA') }}</el-button>
        </div>
        <div class="step-box" :class="{ done: data.latest_inject?.status === 'succeeded' }">
          <div class="step-title">{{ $t('overview.step.inject') }}</div>
          <div class="muted small">
            <template v-if="data.latest_inject">
              {{ $t('最近：{0}（{1} 条）', { 0: data.latest_inject.status, 1: data.latest_inject.entries_applied || 0 }) }}
            </template>
            <template v-else>{{ $t('尚未回填') }}</template>
          </div>
          <el-button size="small" text type="primary" @click="$emit('action', 'inject')">{{ $t('预览并回填') }}</el-button>
        </div>
      </div>

      <div class="overview-meta">
        <el-tag size="small" :type="data.llm_configured ? 'success' : 'warning'">
          {{ $t('模型：{0}', { 0: data.llm_configured ? $t('已配置') : $t('未配置') }) }}
        </el-tag>
        <el-tag size="small" :type="data.external_tools?.assetstudio?.available ? 'success' : 'info'">
          {{ $t('Unity 工具：{0}', { 0: data.external_tools?.assetstudio?.available ? $t('可用') : $t('未配置') }) }}
        </el-tag>
        <el-tag v-if="data.active_job" size="small" type="warning">
          {{ $t('运行中：{0}', { 0: data.active_job.title || data.active_job.kind }) }}
        </el-tag>
        <span v-if="data.next_action" class="muted small">
          {{ $t('建议下一步：{0}（{1}）', { 0: data.next_action.label, 1: data.next_action.reason }) }}
        </span>
      </div>

      <el-alert
        v-if="data.next_action"
        :type="data.next_action.kind === 'qa' ? 'warning' : 'info'"
        :closable="false"
        class="next-action"
      >
        <template #title>
          <b>{{ $t('下一步：{0}', { 0: data.next_action.label }) }}</b>
          <span class="muted small" style="margin-left: 8px">{{ data.next_action.reason }}</span>
          <el-button
            size="small"
            type="primary"
            style="margin-left: 12px"
            @click="$emit('action', data.next_action.kind)"
          >
            {{ data.next_action.label }}
          </el-button>
        </template>
      </el-alert>
    </div>
  </el-card>
</template>

<script setup>
import { t } from '../i18n'

import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api'

const props = defineProps({ projectId: { type: Number, required: true } })
const emit = defineEmits(['action'])
const data = ref(null)
const loading = ref(false)

const charPct = computed(() => {
  const s = data.value?.stats || {}
  return s.src_chars ? Math.round((s.done_chars * 100) / s.src_chars) : 0
})

async function load() {
  if (!props.projectId) return
  loading.value = true
  try {
    data.value = await api.get(`/api/projects/${props.projectId}/overview`)
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

onMounted(load)
watch(() => props.projectId, load)
defineExpose({ reload: load })
</script>

<style scoped>
.overview-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.step-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px;
}
.step-box {
  border: 1px solid var(--el-border-color-light);
  border-radius: 6px;
  padding: 8px 10px;
  background: var(--el-fill-color-lighter);
}
.step-box.done {
  border-color: var(--el-color-success-light-5);
}
.step-title {
  font-weight: 600;
  margin-bottom: 4px;
}
.overview-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
}
.next-action {
  margin-top: 10px;
}
</style>
