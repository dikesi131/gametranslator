<template>
  <div>
    <el-badge :value="activeJobs.length" :hidden="!activeJobs.length" class="task-badge">
      <el-button circle size="small" :loading="loading && !jobs.length" @click="drawer = true; poll()">
        <el-icon><List /></el-icon>
      </el-button>
    </el-badge>

    <el-drawer v-model="drawer" title="后台任务" size="440px" append-to-body>
      <div class="task-head">
        <span class="muted small">运行中 {{ activeJobs.length }} 个 · 最近 {{ jobs.length }} 个</span>
        <el-button size="small" text @click="poll">刷新</el-button>
      </div>
      <div v-if="!jobs.length" class="muted small">暂无任务</div>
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
          <template v-if="job.failed"> · 失败 {{ job.failed }}</template>
          <template v-if="job.skipped"> · 跳过 {{ job.skipped }}</template>
        </div>
        <div v-if="job.error" class="err small">{{ job.error }}</div>
        <div class="task-foot">
          <span class="muted small">{{ job.started_at || job.created_at || '' }}</span>
          <el-button v-if="job.running" size="small" type="danger" plain @click="cancel(job)">
            取消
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

const drawer = ref(false)
const jobs = ref([])
const loading = ref(false)
let timer = null

const activeJobs = computed(() => jobs.value.filter((j) => j.running))

function statusLabel(status) {
  return {
    queued: '排队中',
    running: '运行中',
    succeeded: '已完成',
    failed: '失败',
    cancelled: '已取消',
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
    ElMessage.info('已发送取消请求')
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
