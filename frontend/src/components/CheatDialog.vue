<template>
  <el-dialog
    :model-value="modelValue"
    :title="`作弊 / 工具 — ${project?.name || ''}`"
    width="900px"
    append-to-body
    @update:model-value="emit('update:modelValue', $event)"
    @open="loadAll"
  >
    <el-tabs v-model="activeTab">
      <el-tab-pane label="作弊面板（Cheat UI 增强版）" name="cheatui">
        <div v-loading="statusLoading">
          <div class="muted small" style="margin-bottom: 8px">
            Translator Cheat UI 基于 MIT 许可的 Cheat UI v1.14.1，单面板统一安装（Ctrl+C 开关，右上角半透明）；
            增强功能包含回想/事件助手、存档备份/自动备份、更多数值锁定、扩展数据库与原始 JSON 编辑器。
            安装/升级会备份原 cheat 目录和 main.js。
          </div>

          <el-descriptions v-if="status" :column="2" border size="small">
            <el-descriptions-item label="引擎">{{ status.engine }}</el-descriptions-item>
            <el-descriptions-item label="安装状态">
              <el-tag v-if="status.installed" type="success" size="small">已安装</el-tag>
              <el-tag v-else type="warning" size="small">未安装 / 不完整</el-tag>
              <span v-if="status.installed_version" style="margin-left: 6px">
                <template v-if="status.installed_flavor === 'translator'">
                  Translator 增强版 v{{ status.installed_enhancement_version || '1.0.0' }}
                  （基础 v{{ status.installed_version }}）
                </template>
                <template v-else>上游 Cheat UI v{{ status.installed_version }}</template>
              </span>
            </el-descriptions-item>
            <el-descriptions-item label="本地源包">
              <template v-if="status.package_available">
                {{ status.package_bundled ? '内置 Translator 增强版' : '外部源包' }}
                v{{ status.package_version }}
                <span v-if="status.package_enhancement_version" class="muted small">
                  / 增强 v{{ status.package_enhancement_version }}
                </span>
                <span v-if="status.package_edition" class="muted small">（{{ status.package_edition }}）</span>
              </template>
              <span v-else class="muted small">未找到</span>
            </el-descriptions-item>
            <el-descriptions-item label="源包路径">
              <span class="path small">{{ status.package_path || '—' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="main.js 加载">
              {{ status.main_js_loaded ? '已注入' : '未注入' }}
            </el-descriptions-item>
            <el-descriptions-item label="文件一致性">
              <template v-if="status.package_available">
                目录 {{ status.dir_match ? '一致' : '不一致' }} ·
                版本文件 {{ status.version_match ? '一致' : '不一致' }}
              </template>
              <template v-else>—</template>
            </el-descriptions-item>
            <el-descriptions-item label="旧版备份">
              {{ status.backup_exists ? status.backup_path : '无' }}
            </el-descriptions-item>
            <el-descriptions-item label="安装器">
              <el-tag :type="status.installer_available ? 'success' : 'danger'" size="small">
                {{ status.installer_available ? '可用' : '未找到' }}
              </el-tag>
            </el-descriptions-item>
          </el-descriptions>

          <el-alert
            v-if="status?.package_error"
            type="warning"
            :closable="false"
            style="margin-top: 8px"
            :title="status.package_error"
          />
          <el-alert
            v-if="status?.update_available"
            type="info"
            :closable="false"
            style="margin-top: 8px"
            :title="status.installed_flavor === 'translator'
              ? `检测到增强版更新：v${status.installed_version} / 增强 v${status.installed_enhancement_version} → v${status.package_version} / 增强 v${status.package_enhancement_version}`
              : `可升级为 Translator 增强版（当前为上游 Cheat UI v${status.installed_version}，目标基础 v${status.package_version}）`"
          />
          <el-alert
            v-if="status && status.package_available && status.installed && status.requires_force"
            type="warning"
            :closable="false"
            style="margin-top: 8px"
            title="当前安装文件与本地增强包不一致（例如从上游 Cheat UI 升级）；升级/修复需要勾选「强制替换」后执行。"
          />

          <div style="margin-top: 12px">
            <el-checkbox v-model="cheatForce">强制替换 / 清理（--force）</el-checkbox>
            <span class="muted small" style="margin-left: 8px">
              已有不同版本或缺少 main.js.bak-cheat 时需要
            </span>
          </div>

          <el-space wrap style="margin-top: 10px">
            <el-button size="small" :loading="statusLoading" @click="loadStatus">刷新状态</el-button>
            <el-button size="small" :loading="cheatBusy" :disabled="!status?.package_available"
                       @click="doCheatInstall(true)">预览安装/升级</el-button>
            <el-button size="small" type="primary" :loading="cheatBusy"
                       :disabled="!status?.package_available"
                       @click="doCheatInstall(false)">
              {{ status?.installed
                ? (status.installed_flavor === 'translator' ? '修复 / 重装增强版' : '升级为增强版')
                : '安装 Translator 增强版' }}
            </el-button>
            <el-button size="small" :loading="cheatBusy" :disabled="!status?.installed && !status?.cheat_dir_exists"
                       @click="doCheatUninstall(true)">预览卸载</el-button>
            <el-button size="small" type="danger" plain :loading="cheatBusy"
                       :disabled="!status?.installed && !status?.cheat_dir_exists"
                       @click="doCheatUninstall(false)">卸载 Cheat UI</el-button>
          </el-space>

          <el-alert v-if="status" type="info" :closable="false" style="margin-top: 10px"
                    title="卸载只移除 Cheat UI（cheat/、版本文件和 main.js 加载块），不会动 Hendrix 插件、CSV 或 plugins.js。" />

          <pre v-if="cheatLog" class="cheat-log">{{ cheatLog }}</pre>
        </div>
      </el-tab-pane>

      <el-tab-pane label="存档编辑" name="saves">
        <el-alert type="warning" :closable="false" style="margin-bottom: 10px"
                  title="编辑前请先关闭游戏。修改会直接写入存档原文件；保存前会自动备份原存档到 save/_translator_backups/。" />

        <div class="save-toolbar">
          <el-select v-model="selectedSlot" placeholder="选择存档" style="width: 420px"
                     :disabled="savesLoading || !saves.length" @change="loadSaveDetail">
            <el-option v-for="s in saves" :key="s.slot" :value="s.slot"
                       :label="saveOptionLabel(s)" />
          </el-select>
          <el-button size="small" :loading="savesLoading" @click="refreshSaves">刷新存档</el-button>
          <span class="muted small path">{{ saveDir || '' }}</span>
        </div>

        <el-alert v-if="!savesLoading && !saves.length" type="info" :closable="false"
                  title="未找到 file*.rpgsave / file*.rmmzsave 存档文件" />

        <div v-if="saveDetail" v-loading="saveLoading">
          <div class="muted small" style="margin: 6px 0 10px">
            {{ saveDetail.file }} · {{ fmtSize(saveDetail.size) }} · 修改时间 {{ fmtTime(saveDetail.mtime) }}
            · 编码 {{ saveDetail.codec }}
          </div>

          <el-form label-width="100px" size="small">
            <el-form-item :label="`金钱${saveDetail.currency_unit ? `（${saveDetail.currency_unit}）` : ''}`">
              <el-input-number v-model="editSave.gold" :min="0" :max="999999999" />
            </el-form-item>
          </el-form>

          <el-tabs v-model="invTab" type="border-card" class="inner-tabs">
            <el-tab-pane v-for="tab in invTabs" :key="tab.key" :label="tab.label" :name="tab.key">
              <el-table :data="editSave[tab.key]" size="small" border max-height="220">
                <el-table-column prop="id" label="ID" width="70" />
                <el-table-column prop="name" label="名称" min-width="180" />
                <el-table-column label="数量" width="150">
                  <template #default="{ row }">
                    <el-input-number v-model="row.count" :min="0" :max="9999" size="small"
                                     style="width: 120px" />
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="80">
                  <template #default="{ row, $index }">
                    <el-button size="small" text type="danger"
                               @click="editSave[tab.key].splice($index, 1)">移除</el-button>
                  </template>
                </el-table-column>
                <template #empty>
                  <span class="muted small">当前没有{{ tab.label }}</span>
                </template>
              </el-table>
              <div class="add-row">
                <el-select v-model="addForm[tab.key].id" filterable placeholder="选择要添加的项目"
                           style="width: 280px" size="small">
                  <el-option v-for="opt in saveDetail.catalogs[tab.key]" :key="opt.id"
                             :value="opt.id" :label="`${opt.id} · ${opt.name}`" />
                </el-select>
                <el-input-number v-model="addForm[tab.key].count" :min="1" :max="9999"
                                 size="small" style="width: 110px" />
                <el-button size="small" type="primary" plain
                           @click="addInventory(tab.key)">添加</el-button>
              </div>
            </el-tab-pane>
          </el-tabs>

          <el-tabs v-model="flagTab" type="border-card" class="inner-tabs">
            <el-tab-pane label="开关" name="switches">
              <el-input v-model="switchFilter" size="small" clearable
                        placeholder="按名称/ID 过滤开关" style="width: 260px; margin-bottom: 8px" />
              <el-table :data="filteredSwitches" size="small" border max-height="220">
                <el-table-column prop="id" label="ID" width="70" />
                <el-table-column prop="name" label="名称" min-width="280" />
                <el-table-column label="值" width="100">
                  <template #default="{ row }">
                    <el-switch v-model="row.value" />
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>
            <el-tab-pane label="变量" name="variables">
              <el-input v-model="varFilter" size="small" clearable
                        placeholder="按名称/ID 过滤变量" style="width: 260px; margin-bottom: 8px" />
              <el-table :data="filteredVariables" size="small" border max-height="220">
                <el-table-column prop="id" label="ID" width="70" />
                <el-table-column prop="name" label="名称" min-width="280" />
                <el-table-column label="值" width="190">
                  <template #default="{ row }">
                    <el-input-number v-model="row.value" :min="-999999999" :max="999999999"
                                     size="small" style="width: 160px" />
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>
          </el-tabs>

          <div class="save-actions">
            <el-button type="primary" :loading="saveBusy" @click="saveChanges">保存修改</el-button>
            <el-select v-model="restoreBackup" placeholder="选择备份" size="small"
                       style="width: 320px" :disabled="!saveDetail.backups?.length">
              <el-option v-for="b in saveDetail.backups" :key="b" :value="b" :label="b" />
            </el-select>
            <el-button size="small" type="warning" plain :loading="saveBusy"
                       :disabled="!saveDetail.backups?.length" @click="restoreFromBackup">
              恢复备份
            </el-button>
          </div>
          <div v-if="saveDetail.backups?.length" class="muted small" style="margin-top: 6px">
            已有 {{ saveDetail.backups.length }} 个备份（保存在 save/_translator_backups/）
          </div>
        </div>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <el-button @click="close">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const props = defineProps({
  modelValue: Boolean,
  project: { type: Object, default: null },
})
const emit = defineEmits(['update:modelValue'])

const activeTab = ref('cheatui')
const status = ref(null)
const statusLoading = ref(false)
const cheatBusy = ref(false)
const cheatForce = ref(false)
const cheatLog = ref('')

const saves = ref([])
const savesLoading = ref(false)
const saveDir = ref('')
const selectedSlot = ref('')
const saveDetail = ref(null)
const saveLoading = ref(false)
const saveBusy = ref(false)
const restoreBackup = ref('')
const invTab = ref('items')
const flagTab = ref('switches')
const switchFilter = ref('')
const varFilter = ref('')

const invTabs = [
  { key: 'items', label: '道具' },
  { key: 'weapons', label: '武器' },
  { key: 'armors', label: '防具' },
]

const editSave = reactive({ gold: 0, items: [], weapons: [], armors: [], switches: [], variables: [] })
const addForm = reactive({
  items: { id: null, count: 1 },
  weapons: { id: null, count: 1 },
  armors: { id: null, count: 1 },
})
let original = { gold: 0, items: {}, weapons: {}, armors: {}, switches: {}, variables: {} }

const filteredSwitches = computed(() => {
  const q = switchFilter.value.trim().toLowerCase()
  if (!q) return editSave.switches
  return editSave.switches.filter(
    (r) => String(r.id).includes(q) || String(r.name).toLowerCase().includes(q))
})
const filteredVariables = computed(() => {
  const q = varFilter.value.trim().toLowerCase()
  if (!q) return editSave.variables
  return editSave.variables.filter(
    (r) => String(r.id).includes(q) || String(r.name).toLowerCase().includes(q))
})

function fmtTime(ts) {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString()
}
function fmtSize(n) {
  return n >= 1024 ? `${(n / 1024).toFixed(1)} KB` : `${n} B`
}
function saveOptionLabel(s) {
  const parts = [`file${s.index}`, fmtSize(s.size), fmtTime(s.mtime)]
  if (s.error) parts.push(`读取失败`)
  else {
    if (s.gold !== undefined) parts.push(`金钱 ${s.gold}`)
    if (s.map_id) parts.push(`地图 ${s.map_id}`)
  }
  return parts.join(' · ')
}

function close() {
  emit('update:modelValue', false)
}

async function loadAll() {
  if (!props.project?.id) return
  cheatLog.value = ''
  await Promise.all([loadStatus(), refreshSaves()])
}

// ---------- Cheat UI ----------

async function loadStatus() {
  if (!props.project?.id) return
  statusLoading.value = true
  try {
    status.value = await api.get(`/api/projects/${props.project.id}/cheat/status`)
    cheatForce.value = Boolean(status.value?.requires_force)
  } catch { /* 已提示 */ } finally {
    statusLoading.value = false
  }
}

function applyCheatResult(r, title) {
  cheatLog.value = r.log || JSON.stringify(r, null, 2)
  if (r.ok === false) ElMessage.error(`${title}：失败`)
  else ElMessage.success(title)
  if (r.status) {
    status.value = r.status
    cheatForce.value = Boolean(r.status.requires_force)
  }
}

async function doCheatInstall(dry) {
  cheatBusy.value = true
  try {
    const r = await api.post(`/api/projects/${props.project.id}/cheat/install`, {
      dry_run: dry,
      force: cheatForce.value,
    })
    applyCheatResult(r, dry ? 'Cheat UI 安装预览完成' : 'Cheat UI 已安装/升级')
  } catch { /* 已提示 */ } finally {
    cheatBusy.value = false
  }
}

async function doCheatUninstall(dry) {
  if (!dry) {
    try {
      await ElMessageBox.confirm(
        '将移除 Cheat UI（cheat/、版本文件和 main.js 加载块），不会影响 Hendrix/CSV。确定继续？',
        '卸载 Cheat UI',
        { type: 'warning' },
      )
    } catch {
      return
    }
  }
  cheatBusy.value = true
  try {
    const r = await api.post(`/api/projects/${props.project.id}/cheat/uninstall`, {
      dry_run: dry,
      force: cheatForce.value,
    })
    applyCheatResult(r, dry ? 'Cheat UI 卸载预览完成' : 'Cheat UI 已卸载')
  } catch { /* 已提示 */ } finally {
    cheatBusy.value = false
  }
}

// ---------- 存档编辑 ----------

async function refreshSaves() {
  if (!props.project?.id) return
  savesLoading.value = true
  try {
    const r = await api.get(`/api/projects/${props.project.id}/cheat/saves`)
    saves.value = r.saves || []
    saveDir.value = r.save_dir || ''
    if (!saves.value.some((s) => s.slot === selectedSlot.value)) {
      selectedSlot.value = saves.value.length ? saves.value[saves.value.length - 1].slot : ''
    }
    if (selectedSlot.value) await loadSaveDetail()
    else {
      saveDetail.value = null
      restoreBackup.value = ''
    }
  } catch { /* 已提示 */ } finally {
    savesLoading.value = false
  }
}

function normalizeInventory(rows) {
  return (rows || []).map((r) => ({ id: r.id, name: r.name, count: r.count }))
}
function normalizeNamed(rows, withBool) {
  return (rows || []).map((r) => ({
    id: r.id,
    name: r.name,
    value: withBool ? Boolean(r.value) : (typeof r.value === 'number' ? r.value : 0),
  }))
}
function rememberOriginal() {
  const toMap = (rows) => Object.fromEntries(rows.map((r) => [String(r.id), r]))
  original = {
    gold: editSave.gold,
    items: toMap(editSave.items),
    weapons: toMap(editSave.weapons),
    armors: toMap(editSave.armors),
    switches: toMap(editSave.switches),
    variables: toMap(editSave.variables),
  }
  // 变量原始值单独保存归一化数值，便于比较 null -> 0 不产生修改
  for (const r of editSave.variables) {
    const raw = saveDetail.value?.variables?.find((x) => x.id === r.id)?.value
    original.variables[String(r.id)] = typeof raw === 'number' ? raw : 0
  }
}

async function loadSaveDetail() {
  if (!props.project?.id || !selectedSlot.value) return
  saveLoading.value = true
  try {
    const detail = await api.get(
      `/api/projects/${props.project.id}/cheat/saves/${selectedSlot.value}`)
    saveDetail.value = detail
    editSave.gold = detail.gold
    editSave.items = normalizeInventory(detail.items)
    editSave.weapons = normalizeInventory(detail.weapons)
    editSave.armors = normalizeInventory(detail.armors)
    editSave.switches = normalizeNamed(detail.switches, true)
    editSave.variables = normalizeNamed(detail.variables, false)
    for (const tab of invTabs) {
      addForm[tab.key].id = null
      addForm[tab.key].count = 1
    }
    restoreBackup.value = detail.backups?.[0] || ''
    rememberOriginal()
  } catch {
    saveDetail.value = null
  } finally {
    saveLoading.value = false
  }
}

function addInventory(kind) {
  const form = addForm[kind]
  if (!form.id) return ElMessage.warning('请先选择要添加的项目')
  const catalog = saveDetail.value?.catalogs?.[kind] || []
  const item = catalog.find((x) => x.id === form.id)
  if (!item) return
  const existing = editSave[kind].find((r) => r.id === form.id)
  if (existing) {
    existing.count = Math.min(9999, Number(existing.count) + Number(form.count || 1))
  } else {
    editSave[kind].push({ id: item.id, name: item.name, count: Number(form.count || 1) })
  }
  form.id = null
  form.count = 1
}

function buildSavePatch() {
  const patch = {}
  if (Number(editSave.gold) !== Number(original.gold)) patch.gold = Number(editSave.gold)
  for (const kind of ['items', 'weapons', 'armors']) {
    const changed = {}
    const currentIds = new Set()
    for (const row of editSave[kind]) {
      const key = String(row.id)
      currentIds.add(key)
      const orig = original[kind][key]
      const count = Number(row.count)
      if (!orig || Number(orig.count) !== count) changed[key] = count
    }
    for (const key of Object.keys(original[kind])) {
      if (!currentIds.has(key)) changed[key] = 0
    }
    if (Object.keys(changed).length) patch[kind] = changed
  }
  const switches = {}
  for (const row of editSave.switches) {
    const key = String(row.id)
    const orig = Boolean(original.switches[key]?.value)
    if (Boolean(row.value) !== orig) switches[key] = Boolean(row.value)
  }
  if (Object.keys(switches).length) patch.switches = switches
  const variables = {}
  for (const row of editSave.variables) {
    const key = String(row.id)
    const val = Number(row.value)
    if (!Number.isInteger(val)) continue
    if (val !== Number(original.variables[key] ?? 0)) variables[key] = val
  }
  if (Object.keys(variables).length) patch.variables = variables
  return patch
}

async function saveChanges() {
  const patch = buildSavePatch()
  if (!Object.keys(patch).length) return ElMessage.info('没有修改')
  try {
    await ElMessageBox.confirm(
      '将修改存档原文件，并在写入前自动备份原存档。请确认游戏已关闭。',
      '保存存档修改',
      { type: 'warning' },
    )
  } catch {
    return
  }
  saveBusy.value = true
  try {
    const r = await api.put(
      `/api/projects/${props.project.id}/cheat/saves/${selectedSlot.value}`, patch)
    ElMessage.success(`存档已保存${r.backup ? `，备份: ${r.backup}` : ''}`)
    saveDetail.value = r
    editSave.gold = r.gold
    editSave.items = normalizeInventory(r.items)
    editSave.weapons = normalizeInventory(r.weapons)
    editSave.armors = normalizeInventory(r.armors)
    editSave.switches = normalizeNamed(r.switches, true)
    editSave.variables = normalizeNamed(r.variables, false)
    restoreBackup.value = r.backups?.[0] || ''
    rememberOriginal()
    await refreshSaves()
  } catch { /* 已提示 */ } finally {
    saveBusy.value = false
  }
}

async function restoreFromBackup() {
  if (!restoreBackup.value) return ElMessage.warning('请选择要恢复的备份')
  try {
    await ElMessageBox.confirm(
      `将用备份 ${restoreBackup.value} 覆盖当前存档（当前文件也会先自动备份）。确定继续？`,
      '恢复存档备份',
      { type: 'warning' },
    )
  } catch {
    return
  }
  saveBusy.value = true
  try {
    const r = await api.post(
      `/api/projects/${props.project.id}/cheat/saves/${selectedSlot.value}/restore`,
      { backup: restoreBackup.value })
    ElMessage.success(`已恢复备份 ${r.restored_from}`)
    saveDetail.value = r
    editSave.gold = r.gold
    editSave.items = normalizeInventory(r.items)
    editSave.weapons = normalizeInventory(r.weapons)
    editSave.armors = normalizeInventory(r.armors)
    editSave.switches = normalizeNamed(r.switches, true)
    editSave.variables = normalizeNamed(r.variables, false)
    restoreBackup.value = r.backups?.[0] || ''
    rememberOriginal()
    await refreshSaves()
  } catch { /* 已提示 */ } finally {
    saveBusy.value = false
  }
}

watch(() => props.modelValue, (open) => {
  if (open && props.project?.id) activeTab.value = 'cheatui'
})
</script>

<style scoped>
.path {
  word-break: break-all;
}
.cheat-log {
  max-height: 200px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 12px;
  background: var(--el-fill-color-light);
  padding: 8px;
  border-radius: 4px;
  margin-top: 10px;
}
.save-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.inner-tabs {
  margin-top: 8px;
}
.add-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
}
.save-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 12px;
}
</style>
