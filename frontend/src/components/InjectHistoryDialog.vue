<template>
  <el-dialog
    :model-value="modelValue"
    :title="$t('回填历史与回滚')"
    width="760px"
    append-to-body
    @update:model-value="$emit('update:modelValue', $event)"
    @open="load"
  >
    <div class="toolbar">
      <span class="muted small">{{ $t('「直接覆盖游戏」模式会在写入前创建完整备份，可在这里一键回滚；「补丁目录」模式可直接删除输出目录。') }}</span>
      <el-button size="small" :loading="loading" @click="load">{{ $t('刷新') }}</el-button>
    </div>
    <el-table :data="rows" size="small" border v-loading="loading" max-height="420">
      <el-table-column prop="id" label="#" width="56" />
      <el-table-column prop="mode" :label="$t('模式')" width="88">
        <template #default="{ row }">{{ row.mode === 'game' ? $t('覆盖游戏') : $t('补丁目录') }}</template>
      </el-table-column>
      <el-table-column :label="$t('状态')" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="entries_applied" :label="$t('译文')" width="70" />
      <el-table-column :label="$t('文件/验证')" min-width="170">
        <template #default="{ row }">
          <div>{{ $t('{0} 个文件', { 0: row.files?.preview?.length || row.files?.length || 0 }) }}</div>
          <div class="small" :class="row.verify?.ok ? 'ok' : 'err'">
            {{ row.verify?.ok ? $t('验证通过') : $t('验证未通过') }}
          </div>
          <div v-if="row.errors?.length" class="err small">{{ row.errors[0] }}</div>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" :label="$t('时间')" width="170" />
      <el-table-column :label="$t('操作')" width="100" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="row.mode === 'game' && row.backup_dir && row.status !== 'rolled_back'"
            size="small"
            type="warning"
            plain
            :loading="busyId === row.id"
            @click="rollback(row)"
          >{{ $t('回滚') }}</el-button>
          <span v-else class="muted small">—</span>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty :description="$t('暂无回填记录')" :image-size="60" />
      </template>
    </el-table>
  </el-dialog>
</template>

<script setup>
import { t } from '../i18n'

import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const props = defineProps({
  modelValue: Boolean,
  projectId: { type: Number, required: true },
})
const emit = defineEmits(['update:modelValue', 'rolled-back'])
const rows = ref([])
const loading = ref(false)
const busyId = ref(0)

function statusLabel(s) {
  return {
    running: t('运行中'),
    succeeded: t('成功'),
    failed: t('失败'),
    verification_failed: t('验证失败'),
    rolled_back: t('已回滚'),
  }[s] || s
}
function statusType(s) {
  return {
    succeeded: 'success',
    failed: 'danger',
    verification_failed: 'warning',
    rolled_back: 'info',
    running: '',
  }[s] || 'info'
}

async function load() {
  if (!props.projectId) return
  loading.value = true
  try {
    const r = await api.get(`/api/projects/${props.projectId}/inject/operations?limit=30`)
    rows.value = r.operations || []
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

async function rollback(row) {
  try {
    await ElMessageBox.confirm(
      t('将把操作 #{0} 修改过的游戏文件恢复到回填前状态（当前状态会先保存安全备份）。确定继续？', [row.id]),
      t('回滚回填'),
      { type: 'warning' },
    )
  } catch {
    return
  }
  busyId.value = row.id
  try {
    let r
    try {
      r = await api.post(`/api/projects/${props.projectId}/inject/operations/${row.id}/rollback`)
    } catch (err) {
      // 按状态码分支：后端 409 表示文件已被改动，需要强制确认（不匹配消息文本，切语言也不会失效）
      if (err?.status !== 409) throw err
      try {
        await ElMessageBox.confirm(
          t('部分文件在回填后被修改（可能是游戏更新或手动改动）。确定强制回滚到回填前状态？'),
          t('强制回滚'),
          { type: 'warning' },
        )
      } catch {
        return
      }
      r = await api.post(
        `/api/projects/${props.projectId}/inject/operations/${row.id}/rollback`,
        { force: true })
    }
    ElMessage.success(t('已恢复 {0} 个文件', [r.restored?.length || 0]))
    emit('rolled-back', r)
    await load()
  } catch { /* 已提示 */ } finally {
    busyId.value = 0
  }
}
</script>

<style scoped>
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.ok {
  color: var(--el-color-success);
}
.err {
  color: var(--el-color-danger);
}
</style>
