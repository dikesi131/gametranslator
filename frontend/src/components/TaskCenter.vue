<template>
  <div>
    <el-badge :value="activeJobs.length" :hidden="!activeJobs.length" class="task-badge">
      <el-button circle size="small" :loading="loading && !jobs.length" @click="drawer = true; poll()">
        <el-icon><List /></el-icon>
      </el-button>
    </el-badge>

    <el-drawer v-model="drawer" :title="$t('tasks.title')" size="440px" append-to-body>
      <div class="task-head">
        <span class="muted small">{{ $t('tasks.running', { count: activeJobs.length, total: jobs.length }) }}</span>
        <el-button size="small" text @click="poll">{{ $t('tasks.refresh') }}</el-button>
      </div>
      <div v-if="!jobs.length" class="muted small">{{ $t('tasks.empty') }}</div>
      <div v-for="job in jobs" :key="job.id" class="task-item">
        <div class="task-title">
          <b>{{ job.title || job.kind }}</b>
          <el-tag size="small" :type="statusType(job.status)">{{ statusLabel(job.status) }}</el-tag>
        </div>
        <el-progress
          v-if="job.total"
          :percentage="pct(job)"
          :stroke-width="10"
          :status="job.status === 'failed' ? 'exception' : job.status === 'succeeded' ? 'success' : ''"
        />
        <div class="muted small">
          {{ job.stage || '' }}
          <template v-if="job.total"> · {{ job.done }} / {{ job.total }}</template>
          <template v-if="job.failed"> · {{ $t('失败 {0}', { 0: job.failed }) }}</template>
          <template v-if="job.skipped"> · {{ $t('跳过 {0}', { 0: job.skipped }) }}</template>
        </div>
        <div v-if="job.error" class="err small">{{ job.error }}</div>
        <div class="task-foot">
          <span class="muted small">{{ job.started_at || job.created_at || '' }}</span>
          <el-button v-if="job.running && job.cancellable !== false" size="small" type="danger" plain @click="cancel(job)">
            {{ $t('tasks.cancel') }}
          </el-button>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { t } from '../i18n'

const drawer = ref(false)
const jobs = ref([])
const loading = ref(false)
let timer = null

const activeJobs = computed(() => jobs.value.filter((j) => j.running))

function statusLabel(status) {
  return {
    queued: t('tasks.queued'),
    running: t('tasks.runningOne'),
    succeeded: t('tasks.succeeded'),
    failed: t('tasks.failed'),
    cancelled: t('tasks.cancelled'),
  }[status] || status
}
function statusType(status) {
  return { succeeded: 'success', failed: 'danger', running: '', cancelled: 'info' }[status] || 'info'
}
function pct(job) {
  const base = Number(job.total) || 0
  if (!base) return 0
  const done = Number(job.done || 0) + Number(job.failed || 0)
  return Math.min(100, Math.round((done * 100) / base))
}

async function poll() {
  loading.value = true
  try {
    const r = await api.get('/api/tasks')
    jobs.value = r.jobs || []
  } catch { /* 忽略轮询错误 */ } finally {
    loading.value = false
  }
}

async function cancel(job) {
  try {
    await api.post(`/api/tasks/${job.id}/cancel`)
    ElMessage.info(t('已发送取消请求'))
    poll()
  } catch { /* 已提示 */ }
}

onMounted(() => {
  poll()
  timer = setInterval(poll, 2500)
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.task-badge {
  position: fixed;
  top: 12px;
  right: 16px;
  z-index: 2000;
}
.task-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.task-item {
  border: 1px solid var(--el-border-color-light);
  border-radius: 6px;
  padding: 8px 10px;
  margin-bottom: 8px;
}
.task-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}
.task-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 6px;
}
.err {
  color: var(--el-color-danger);
}
</style>
