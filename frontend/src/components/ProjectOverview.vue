<template>
  <el-card shadow="never" class="overview-card" v-loading="loading">
    <template #header>
      <div class="overview-head">
        <b>{{ $t('overview.title') }}</b>
        <el-button size="small" text :loading="loading" @click="load">刷新</el-button>
      </div>
    </template>

    <div v-if="data" class="overview-body">
      <div class="step-grid">
        <div class="step-box" :class="{ done: data.stats?.total > 0 }">
          <div class="step-title">{{ $t('overview.step.extract') }}</div>
          <div class="muted small">共 {{ data.stats?.total || 0 }} 条文本</div>
          <el-button size="small" text type="primary" @click="$emit('action', 'extract')">重新提取</el-button>
        </div>
        <div class="step-box" :class="{ done: data.stats?.total && data.stats?.translated >= data.stats?.total }">
          <div class="step-title">{{ $t('overview.step.translate') }}</div>
          <div class="muted small">
            已译 {{ data.stats?.translated || 0 }} / {{ data.stats?.total || 0 }}
            · 机翻待校 {{ data.stats?.by_status?.mt || 0 }}
          </div>
          <div class="muted small">字符进度 {{ charPct }}%</div>
          <el-button size="small" text type="primary" @click="$emit('action', 'translate')">去翻译</el-button>
        </div>
        <div class="step-box" :class="{ done: !data.stats?.by_status?.mt && data.stats?.translated >= data.stats?.total && data.stats?.total > 0 }">
          <div class="step-title">{{ $t('overview.step.review') }}</div>
          <div class="muted small">已翻 {{ data.stats?.by_status?.done || 0 }} · 已校对 {{ data.stats?.by_status?.reviewed || 0 }}</div>
          <el-button size="small" text type="primary" @click="$emit('action', 'review')">查看机翻</el-button>
        </div>
        <div class="step-box" :class="{ done: data.qa_summary?.total === 0 }">
          <div class="step-title">{{ $t('overview.step.qa') }}</div>
          <div class="muted small">
            {{ data.qa_summary?.total || 0 }} 个问题
            <template v-if="data.qa_summary?.by_severity?.error"> · 错误 {{ data.qa_summary.by_severity.error }}</template>
          </div>
          <el-button size="small" text type="primary" @click="$emit('action', 'qa')">打开 QA</el-button>
        </div>
        <div class="step-box" :class="{ done: data.latest_inject?.status === 'succeeded' }">
          <div class="step-title">{{ $t('overview.step.inject') }}</div>
          <div class="muted small">
            <template v-if="data.latest_inject">
              最近：{{ data.latest_inject.status }}
              （{{ data.latest_inject.entries_applied || 0 }} 条）
            </template>
            <template v-else>尚未回填</template>
          </div>
          <el-button size="small" text type="primary" @click="$emit('action', 'inject')">预览并回填</el-button>
        </div>
      </div>

      <div class="overview-meta">
        <el-tag size="small" :type="data.llm_configured ? 'success' : 'warning'">
          模型：{{ data.llm_configured ? '已配置' : '未配置' }}
        </el-tag>
        <el-tag size="small" :type="data.external_tools?.assetstudio?.available ? 'success' : 'info'">
          Unity 工具：{{ data.external_tools?.assetstudio?.available ? '可用' : '未配置' }}
        </el-tag>
        <el-tag v-if="data.active_job" size="small" type="warning">
          运行中：{{ data.active_job.title || data.active_job.kind }}
        </el-tag>
        <span v-if="data.next_action" class="muted small">
          建议下一步：{{ data.next_action.label }}（{{ data.next_action.reason }}）
        </span>
      </div>

      <el-alert
        v-if="data.next_action"
        :type="data.next_action.kind === 'qa' ? 'warning' : 'info'"
        :closable="false"
        class="next-action"
      >
        <template #title>
          <b>下一步：{{ data.next_action.label }}</b>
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
