<template>
  <el-dialog
    v-model="visible"
    :title="$t('onboarding.title')"
    width="700px"
    :close-on-click-modal="false"
    append-to-body
  >
    <el-steps :active="step" finish-status="success" simple style="margin-bottom: 16px">
      <el-step :title="$t('onboarding.step.welcome')" />
      <el-step :title="$t('onboarding.step.llm')" />
      <el-step :title="$t('onboarding.step.tools')" />
      <el-step :title="$t('onboarding.step.done')" />
    </el-steps>

    <div v-if="step === 0">
      <p>{{ $t('这是一个本地运行的游戏汉化工作台：提取文本 → 机翻/人工校对 → 质量检查 → 安全回填。') }}</p>
      <ul class="muted small tips">
        <li>{{ $t('数据库、项目和截图缓存只保存在本机；') }}</li>
        <li>{{ $t('翻译文本只发送到你在下一步配置的模型接口（或你主动开启的免费降级接口）；') }}</li>
        <li>{{ $t('API Key 不会写入') }}<code>config.json</code>{{ $t('，当前存储方式：') }}<b>{{ storageLabel }}</b>；</li>
        <li>{{ $t('游戏目录不会被修改，除非你明确选择「直接覆盖」并确认回填。') }}</li>
      </ul>
    </div>

    <div v-else-if="step === 1">
      <el-form label-width="110px" size="small">
        <el-form-item :label="$t('快捷预设')">
          <el-space wrap>
            <el-button v-for="p in presets" :key="p.name" size="small" @click="applyPreset(p)">
              {{ p.name }}
            </el-button>
          </el-space>
        </el-form-item>
        <el-form-item label="Base URL">
          <el-input v-model="llm.base_url" :placeholder="$t('如 https://api.deepseek.com/v1')" />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input
            v-model="llm.api_key"
            type="password"
            show-password
            :placeholder="apiKeySet ? $t('已保存（{0}），留空不修改', { 0: apiKeyMasked }) : $t('本地 Ollama 可留空')"
          />
        </el-form-item>
        <el-form-item :label="$t('模型名')">
          <el-input v-model="llm.model" :placeholder="$t('如 deepseek-chat / sakura:14b / gpt-4o-mini')" />
        </el-form-item>
        <el-form-item label=" ">
          <el-button :loading="testing" @click="testConnection">{{ $t('onboarding.test') }}</el-button>
          <span class="muted small" style="margin-left: 8px">{{ $t('可先跳过，稍后在设置页配置') }}</span>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="testResult"
        :type="testResult.ok ? 'success' : 'error'"
        :closable="false"
        :title="testResult.ok
          ? $t('连接成功（{0}ms）：{1}', { 0: testResult.latency_ms, 1: testResult.sample || '' })
          : testResult.error"
      />
    </div>

    <div v-else-if="step === 2">
      <p class="muted small">{{ $t('检测本机可用的引擎工具。外部工具可以稍后配置，不影响 RPG Maker 等内置引擎。') }}</p>
      <el-table :data="toolRows" size="small" border>
        <el-table-column prop="label" :label="$t('工具')" width="150" />
        <el-table-column :label="$t('状态')" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.available ? 'success' : 'info'">
              {{ row.available ? $t('可用') : $t('未找到') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="path" :label="$t('路径 / 说明')" min-width="260">
          <template #default="{ row }">
            <div class="path small">{{ row.path || row.hint || '—' }}</div>
            <div v-if="row.path && row.hint" class="muted small">{{ row.hint }}</div>
          </template>
        </el-table-column>
      </el-table>
      <div style="margin-top: 10px">
        <el-button size="small" :loading="loadingStatus" @click="loadStatus">{{ $t('重新检测') }}</el-button>
        <el-button size="small" @click="goSettings">{{ $t('去设置页配置路径') }}</el-button>
      </div>
    </div>

    <div v-else>
      <el-result icon="success" :title="$t('onboarding.ready')" :sub-title="$t('接下来可以新建项目：选择游戏目录 → 自动识别引擎 → 提取文本。')">
        <template #extra>
          <el-button @click="finish(true)">{{ $t('onboarding.start') }}</el-button>
        </template>
      </el-result>
    </div>

    <template #footer>
      <el-button v-if="step < 3" text @click="skip">{{ $t('onboarding.skip') }}</el-button>
      <el-button v-if="step > 0" @click="step--">{{ $t('onboarding.prev') }}</el-button>
      <el-button v-if="step < 2" type="primary" @click="step++">{{ $t('onboarding.next') }}</el-button>
      <el-button v-if="step === 2" type="primary" @click="goFinish">{{ $t('onboarding.next') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { t } from '../i18n'

import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const router = useRouter()

const visible = ref(false)
const step = ref(0)
const loadingStatus = ref(false)
const testing = ref(false)
const status = ref(null)
const testResult = ref(null)
const apiKeyPresent = ref(false)
const llm = reactive({ base_url: '', model: '', api_key: '' })

const presets = [
  { name: 'DeepSeek', base: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { name: 'OpenAI', base: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
  { name: t('Ollama (本地 sakura)'), base: 'http://localhost:11434/v1', model: 'sakura:14b' },
  { name: t('硅基流动'), base: 'https://api.siliconflow.cn/v1', model: '' },
]

const storageLabel = computed(() =>
  status.value?.secret_storage === 'keyring' ? t('系统密钥链') : t('本地权限文件 (0600)'))
const apiKeySet = computed(() => apiKeyPresent.value)
const apiKeyMasked = ref('')

const toolRows = computed(() => {
  const tools = status.value?.external_tools || {}
  const labels = {
    assetstudio: 'AssetStudioMod',
    il2cpp_dumper: 'Il2CppDumper',
    dotnet: t('dotnet 运行时'),
    rpgmaker_installer: t('RPG Maker 安装器'),
    hendrix_plugin: t('Hendrix 插件'),
    hendrix_name_window: t('名字窗口插件'),
    cheat_ui_bundled: t('内置 Cheat UI'),
  }
  return Object.entries(labels).map(([key, label]) => ({
    key,
    label,
    ...(tools[key] || { available: false, path: '', hint: '' }),
  }))
})

function applyPreset(p) {
  llm.base_url = p.base
  if (p.model) llm.model = p.model
}

async function loadStatus() {
  loadingStatus.value = true
  try {
    status.value = await api.get('/api/bootstrap/status')
    const cfg = await api.get('/api/settings')
    if (!llm.base_url) llm.base_url = cfg.llm_base_url || ''
    if (!llm.model) llm.model = cfg.llm_model || ''
    apiKeyPresent.value = Boolean(cfg.llm_api_key_set)
    apiKeyMasked.value = cfg.llm_api_key_masked || ''
  } catch { /* 已提示 */ } finally {
    loadingStatus.value = false
  }
}

function payload() {
  const out = {
    llm_base_url: llm.base_url.trim(),
    llm_model: llm.model.trim(),
  }
  if (llm.api_key.trim()) out.llm_api_key = llm.api_key.trim()
  return out
}

async function testConnection() {
  testing.value = true
  testResult.value = null
  try {
    testResult.value = await api.post('/api/settings/test', { settings: payload() })
  } catch {
    testResult.value = { ok: false, error: t('请求失败') }
  } finally {
    testing.value = false
  }
}

function goSettings() {
  visible.value = false
  router.push('/settings')
}

async function goFinish() {
  try {
    const changes = payload()
    if (Object.values(changes).some((v) => v)) {
      await api.put('/api/settings', { settings: changes })
    }
    step.value = 3
  } catch { /* 已提示 */ }
}

async function finish(silent = false) {
  try {
    await api.post('/api/bootstrap/complete', { onboarding_version: '1' })
    visible.value = false
    if (!silent) ElMessage.success(t('首次设置完成'))
  } catch { /* 已提示 */ }
}

function skip() {
  finish(true)
}

async function open() {
  step.value = 0
  testResult.value = null
  llm.api_key = ''
  await loadStatus()
  visible.value = true
}

onMounted(async () => {
  await loadStatus()
  if (status.value?.first_run) visible.value = true
})

defineExpose({ open })
</script>

<style scoped>
.tips {
  line-height: 1.9;
  padding-left: 18px;
}
.path {
  word-break: break-all;
}
</style>
