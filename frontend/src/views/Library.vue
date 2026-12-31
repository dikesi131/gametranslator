<template>
  <div>
    <div class="page-head">
      <h2>{{ $t('游戏库') }}</h2>
      <div class="scan-bar">
        <el-input
          v-model="root"
          :placeholder="$t('要扫描的目录，如 /home/user/telegames 或 D:\\games')"
          style="width: 380px"
          @keyup.enter="scan"
        />
        <el-button type="primary" :loading="loading" @click="scan">{{ $t('扫描') }}</el-button>
      </div>
    </div>

    <div v-if="summary" class="muted small" style="margin-bottom: 10px">
      {{ $t('共 {0} 项：{1}', { 0: entries.length, 1: summary }) }}
    </div>

    <el-table :data="entries" v-loading="loading" border stripe>
      <el-table-column :label="$t('名称')" min-width="220">
        <template #default="{ row }">
          <b>{{ row.name }}</b>
          <div v-if="row.game_title" class="muted small">{{ row.game_title }}</div>
          <div class="muted small path">{{ row.path }}</div>
        </template>
      </el-table-column>
      <el-table-column :label="$t('类型 / 引擎')" width="150">
        <template #default="{ row }">
          <template v-if="row.type === 'game'">
            <el-tag size="small">{{ row.engine || 'unknown' }}</el-tag>
          </template>
          <span v-else class="muted">{{ row.type }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t('汉化状态')" width="140">
        <template #default="{ row }">
          <el-tag size="small" :type="statusOf(row.status).type">
            {{ statusOf(row.status).label }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t('判断依据')" min-width="240">
        <template #default="{ row }">
          <span class="muted small">{{ (row.evidence || []).join(' · ') }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t('建议')" width="200">
        <template #default="{ row }">
          <span class="small">{{ row.suggestion || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t('操作')" width="250" fixed="right">
        <template #default="{ row }">
          <template v-if="row.type === 'game'">
            <template v-if="row.project_id">
              <el-button size="small" type="primary" @click="openProject(row)">{{ $t('打开项目') }}</el-button>
              <el-button size="small" @click="openImport(row)">{{ $t('导入翻译') }}</el-button>
            </template>
            <el-button
              v-else
              size="small"
              type="primary"
              :loading="adding === row.path"
              @click="addProject(row)"
            >{{ $t('加入项目') }}</el-button>
          </template>
          <span v-else class="muted small">—</span>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty :description="$t('输入目录后点击扫描')" />
      </template>
    </el-table>

    <ImportDialog
      v-model="showImport"
      :project-id="importProject?.project_id || 0"
      :engine="importProject?.engine || ''"
      @done="scan"
    />
  </div>
</template>

<script setup>
import { t } from '../i18n'

import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import ImportDialog from '../components/ImportDialog.vue'

const router = useRouter()
const root = ref(localStorage.getItem('gt_library_root') || '')
const entries = ref([])
const loading = ref(false)
const adding = ref('')
const showImport = ref(false)
const importProject = ref(null)

const STATUS = {
  zh_builtin: { label: t('已内置中文'), type: 'success' },
  zh_patch: { label: t('已打中文补丁'), type: 'success' },
  runtime_csv: { label: t('运行时汉化'), type: 'success' },
  mtool_ready: { label: t('有翻译文件待导入'), type: 'warning' },
  partial: { label: t('部分汉化'), type: 'warning' },
  untranslated: { label: t('未汉化'), type: 'danger' },
  unsupported: { label: t('暂不支持'), type: 'info' },
  not_game: { label: t('非游戏'), type: 'info' },
  error: { label: t('扫描失败'), type: 'danger' },
}
const statusOf = (s) => STATUS[s] || { label: s || t('未知'), type: 'info' }

const summary = computed(() => {
  if (!entries.value.length) return ''
  const counts = {}
  for (const e of entries.value) counts[e.status] = (counts[e.status] || 0) + 1
  return Object.entries(counts)
    .map(([k, v]) => `${statusOf(k).label} ${v}`)
    .join('，')
})

async function scan() {
  if (!root.value.trim()) return ElMessage.warning(t('请填写扫描目录'))
  loading.value = true
  try {
    localStorage.setItem('gt_library_root', root.value.trim())
    const r = await api.get('/api/inventory?root=' + encodeURIComponent(root.value.trim()))
    entries.value = r.entries || []
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

function openProject(row) {
  router.push(`/project/${row.project_id}`)
}

function openImport(row) {
  importProject.value = row
  showImport.value = true
}

async function addProject(row) {
  adding.value = row.path
  try {
    const p = await api.post('/api/projects', { name: row.name, game_dir: row.path })
    await api.post(`/api/projects/${p.id}/extract`)
    row.project_id = p.id
    ElMessage.success(t('已加入项目：{0}', [row.name]))
  } catch { /* 已提示 */ } finally {
    adding.value = ''
  }
}

onMounted(() => {
  if (root.value) scan()
})
</script>

<style scoped>
.scan-bar {
  display: flex;
  gap: 8px;
}
.path {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 300px;
}
</style>
