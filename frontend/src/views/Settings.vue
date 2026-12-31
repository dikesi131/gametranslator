<template>
  <div>
    <div class="page-head">
      <h2>{{ $t('settings.title') }}</h2>
      <div>
        <el-button @click="openOnboarding">{{ $t('settings.wizard') }}</el-button>
        <el-button @click="exportDiagnostics">{{ $t('settings.diagnostics') }}</el-button>
        <el-button :loading="testing" @click="test">{{ $t('settings.test') }}</el-button>
        <el-button type="primary" :loading="saving" @click="save">{{ $t('settings.save') }}</el-button>
      </div>
    </div>

    <el-card shadow="never" style="max-width: 860px">
      <template #header>{{ $t('翻译模型（OpenAI 兼容接口）') }}</template>
      <el-form label-width="130px">
        <el-form-item :label="$t('快捷预设')">
          <el-space wrap>
            <el-button v-for="p in presets" :key="p.name" size="small"
                       @click="applyPreset(p)">{{ p.name }}</el-button>
          </el-space>
        </el-form-item>
        <el-form-item label="Base URL">
          <el-input v-model="form.llm_base_url" :placeholder="$t('如 https://api.deepseek.com/v1')" />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input v-model="form.llm_api_key" type="password" show-password
                    :placeholder="apiKeySet ? $t('已保存（{0}），留空不修改', { 0: apiKeyMasked }) : $t('本地 Ollama 可留空')" />
          <el-button v-if="apiKeySet" size="small" text type="danger"
                     style="margin-left: 8px" @click="clearApiKey">{{ $t('清除已保存 Key') }}</el-button>
          <div class="muted small" style="width: 100%">
            {{ $t('存储方式：') }}{{ secretStorage === 'keyring' ? $t('系统密钥链') : $t('本地权限文件 (0600)') }}{{ $t('；API Key 不会写入 config.json 或数据库。') }}
          </div>
        </el-form-item>
        <el-form-item :label="$t('模型名')">
          <el-input v-model="form.llm_model" :placeholder="$t('如 deepseek-chat / sakura:14b / gpt-4o-mini')" />
        </el-form-item>
        <el-form-item label="Temperature">
          <el-input-number v-model="form.llm_temperature" :min="0" :max="2" :step="0.1" />
        </el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" style="max-width: 860px; margin-top: 12px">
      <template #header>{{ $t('翻译参数') }}</template>
      <el-form label-width="130px">
        <el-form-item :label="$t('源语言 / 目标语言')">
          <el-select v-model="form.src_lang" filterable allow-create default-first-option style="width: 150px">
            <el-option v-for="l in LANGS" :key="l" :label="l" :value="l" />
          </el-select>
          <span style="margin: 0 8px">→</span>
          <el-select v-model="form.tgt_lang" filterable allow-create default-first-option style="width: 150px">
            <el-option v-for="l in LANGS" :key="l" :label="l" :value="l" />
          </el-select>
          <span class="muted small" style="margin-left: 8px">{{ $t('可直接输入其他语言') }}</span>
        </el-form-item>
        <el-form-item :label="$t('每批条数')">
          <el-input-number v-model="form.batch_size" :min="1" :max="50" />
          <span class="muted small" style="margin-left: 8px">{{ $t('一次请求翻译的文本条数，过大易超长/丢条') }}</span>
        </el-form-item>
        <el-form-item :label="$t('并发数')">
          <el-input-number v-model="form.concurrency" :min="1" :max="16" />
          <span class="muted small" style="margin-left: 8px">{{ $t('注意 API 限流，本地模型建议 1~2') }}</span>
        </el-form-item>
        <el-form-item :label="$t('机翻跳过分类')">
          <el-select v-model="form.skip_kinds" multiple clearable collapse-tags collapse-tags-tooltip
                     :max-collapse-tags="3" :placeholder="$t('批量机翻时跳过的分类')" style="width: 100%">
            <el-option v-for="(label, k) in KIND_LABELS" :key="k" :label="label" :value="k" />
          </el-select>
          <div class="muted small">{{ $t('「机翻全部未翻译」时跳过这些分类，不消耗模型额度（默认跳过脚本/插件指令/注释/note 等非玩家可见文本）； 在工作台勾选条目后「机翻选中」不受此限制') }}</div>
        </el-form-item>
        <el-form-item :label="$t('自定义提示词')">
          <el-input v-model="form.system_prompt" type="textarea" :rows="8"
                    :placeholder="defaultPrompt" />
          <div class="muted small">{{ $t('留空则使用上面的内置默认提示词；可用 {src} {tgt} 占位符') }}</div>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" style="max-width: 860px; margin-top: 12px">
      <template #header>{{ $t('翻译降级（免费接口）') }}</template>
      <el-form label-width="130px">
        <el-form-item :label="$t('自动降级')">
          <el-switch v-model="form.fallback_enabled" />
          <span class="muted small" style="margin-left: 8px">{{ $t('LLM 失败/拒译时改用免费接口；未配置 LLM 时也可直接机翻') }}</span>
        </el-form-item>
        <el-form-item :label="$t('启用接口')">
          <el-checkbox-group v-model="form.fallback_providers">
            <el-checkbox value="bing">Bing</el-checkbox>
            <el-checkbox value="mymemory">MyMemory</el-checkbox>
            <el-checkbox value="google">Google</el-checkbox>
          </el-checkbox-group>
          <div class="muted small">{{ $t('固定按 Bing → MyMemory → Google 顺序尝试；无需 API key，可能限流。 Google 在部分网络不可用。') }}</div>
        </el-form-item>
        <el-form-item label=" ">
          <el-button :loading="testingFallback" @click="testFallback">{{ $t('测试免费接口') }}</el-button>
        </el-form-item>
        <div class="muted small">{{ $t('降级会把待翻译文本发送到 Microsoft/Google/MyMemory 等第三方公开接口； 术语表在降级译文中不生效。可随时关闭。') }}</div>
      </el-form>
    </el-card>

    <el-card shadow="never" style="max-width: 860px; margin-top: 12px">
      <template #header>{{ $t('质量检查（QA）') }}</template>
      <el-form label-width="130px">
        <el-form-item :label="$t('禁用的检查')">
          <el-checkbox-group v-model="form.qa_disabled_rules">
            <el-checkbox value="same_as_source">{{ $t('译文与原文相同') }}</el-checkbox>
            <el-checkbox value="kana_left">{{ $t('残留日文假名') }}</el-checkbox>
            <el-checkbox value="control_mismatch">{{ $t('控制符/占位符不一致') }}</el-checkbox>
            <el-checkbox value="glossary_miss">{{ $t('术语表未应用') }}</el-checkbox>
            <el-checkbox value="duplicate_conflict">{{ $t('同原文多译法') }}</el-checkbox>
            <el-checkbox value="length_warning">{{ $t('译文异常增长') }}</el-checkbox>
            <el-checkbox value="whitespace_warning">{{ $t('首尾空白异常') }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item :label="$t('长度告警倍数')">
          <el-input-number v-model="form.qa_max_length_ratio" :min="1" :max="20" :step="0.5" />
          <span class="muted small" style="margin-left: 8px">{{ $t('译文超过原文该倍数时提示（默认 2.5）') }}</span>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" style="max-width: 860px; margin-top: 12px">
      <template #header>{{ $t('引擎工具') }}</template>
      <el-form label-width="130px">
        <el-form-item label="AssetStudioMod">
          <el-input v-model="form.assetstudio_cli_path"
                    :placeholder="$t('留空自动发现：tools/04-Unity/AssetStudioMod_*/CLI/AssetStudioModCLI.exe')" />
          <div class="muted small">{{ $t('Unity 游戏文本提取依赖 AssetStudioMod CLI（下载地址见 tools/04-Unity/README.md）') }}</div>
        </el-form-item>
        <el-form-item label="Il2CppDumper">
          <el-input v-model="form.il2cpp_dumper_path"
                    :placeholder="$t('留空自动发现 tools/04-Unity/Il2CppDumper*/Il2CppDumper*，可填可执行文件或 .dll')" />
          <div class="muted small">{{ $t('IL2CPP 静态提取时先生成 DummyDll 再交给 AssetStudioMod（按游戏文件指纹缓存）； 未配置时走 BepInEx 6 + XUnity.AutoTranslator 运行时方案。') }}</div>
        </el-form-item>
        <el-form-item :label="$t('dotnet 运行时')">
          <el-input v-model="form.il2cpp_dumper_runtime"
                    :placeholder="$t('可选；运行 .dll 版 Il2CppDumper 时使用，留空用 PATH 中的 dotnet')" />
        </el-form-item>
        <el-form-item :label="$t('RPG Maker 安装器')">
          <el-input v-model="form.rpgmaker_installer_path"
                    :placeholder="$t('留空自动发现 tools/01-RPGMaker/scripts/install_rpgmaker_tools.py 或 ~/softwares/')" />
          <div class="muted small">{{ $t('运行时汉化（Hendrix）的安装/检查/卸载脚本') }}</div>
        </el-form-item>
        <el-form-item :label="$t('Hendrix 插件')">
          <el-input v-model="form.hendrix_plugin_path"
                    :placeholder="$t('留空自动发现 ~/softwares/hendrix/Hendrix_Localization.js')" />
          <div class="muted small">{{ $t('Hendrix 是付费商业插件，仅限本机个人使用；不要随补丁/仓库分发。') }}</div>
        </el-form-item>
        <el-form-item :label="$t('名字窗口插件')">
          <el-input v-model="form.hendrix_name_window_path"
                    :placeholder="$t('可选；留空自动发现 ~/softwares/hendrix/Hendrix_NameWindow.js')" />
        </el-form-item>
        <el-form-item :label="$t('Cheat UI 源包')">
          <el-input v-model="form.cheat_package_path"
                    :placeholder="$t('留空使用内置 Translator 增强版；也可填写自定义增强/上游源包目录')" />
          <div class="muted small">{{ $t('默认使用仓库内置的 Translator Cheat UI 增强版（基于 MIT 许可的 Cheat UI v1.14.1）； 此处仅用于高级覆盖/测试，源包需含 mv/www/cheat 或 mz/cheat 与版本文件。') }}</div>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { t } from '../i18n'

import { onMounted, ref } from 'vue'
import { ElMessage, ElNotification } from 'element-plus'
import { api } from '../api'

const form = ref({
  llm_base_url: '', llm_api_key: '', llm_model: '', llm_temperature: 0.3,
  src_lang: t('日语'), tgt_lang: t('简体中文'), batch_size: 10, concurrency: 3,
  skip_kinds: ['script', 'plugin_command', 'comment', 'note'],
  fallback_enabled: true,
  fallback_providers: ['bing', 'mymemory', 'google'],
  assetstudio_cli_path: '',
  il2cpp_dumper_path: '',
  il2cpp_dumper_runtime: '',
  rpgmaker_installer_path: '',
  hendrix_plugin_path: '',
  hendrix_name_window_path: '',
  cheat_package_path: '',
  system_prompt: '',
  qa_disabled_rules: [],
  qa_max_length_ratio: 2.5,
})
const defaultPrompt = ref('')
const saving = ref(false)
const testing = ref(false)
const testingFallback = ref(false)
const apiKeySet = ref(false)
const apiKeyMasked = ref('')
const secretStorage = ref('file')
const clearApiKeyRequested = ref(false)

// 内置语言选项（下拉支持手动输入其他语言）
const LANGS = [t('英语'), t('简体中文'), t('繁体中文'), t('日语'), t('韩语')]

// 全部文本分类（与后端提取 kind 一致），供「机翻跳过分类」选择
const KIND_LABELS = {
  dialogue: t('dialogue · 对话文本'),
  choice: t('choice · 选项'),
  choice_label: t('choice_label · 选项分支标签'),
  scroll_text: t('scroll_text · 滚动文本'),
  comment: t('comment · 事件注释'),
  script: t('script · 脚本代码'),
  plugin_command: t('plugin_command · 插件指令'),
  actor_name: t('actor_name · 事件改演员名'),
  actor_nickname: t('actor_nickname · 事件改昵称'),
  actor_profile: t('actor_profile · 事件改简介'),
  name: t('name · 数据库名称'),
  nickname: t('nickname · 昵称'),
  description: t('description · 说明'),
  profile: t('profile · 简介'),
  note: t('note · 备注标签'),
  message: t('message · 战斗消息'),
  troop_name: t('troop_name · 敌群名'),
  map_name: t('map_name · 地图名'),
  game_title: t('game_title · 游戏标题'),
  vehicle_name: t('vehicle_name · 载具名'),
  currency_unit: t('currency_unit · 货币单位'),
  type_name: t('type_name · 属性/装备类型名'),
  term: t('term · 系统术语'),
  editor_name: t('editor_name · 编辑器标签'),
  text: t('text · PGMMV 游戏文本'),
  unity_text: t('unity_text · Unity UI/TMP 文本'),
  unity_field: t('unity_field · Unity 数据字段'),
  unity_lang: t('unity_lang · Unity StreamingAssets 语言表'),
  tyrano_text: t('tyrano_text · Tyrano 对白行'),
  tyrano_name: t('tyrano_name · Tyrano 说话人名'),
  godot_json: t('godot_json · Godot JSON 标题/名称'),
}

const presets = [
  { name: 'DeepSeek', base: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { name: 'OpenAI', base: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
  { name: t('Ollama (本地 sakura)'), base: 'http://localhost:11434/v1', model: 'sakura:14b' },
  { name: t('硅基流动'), base: 'https://api.siliconflow.cn/v1', model: '' },
  { name: t('阿里百炼'), base: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
]

function applyPreset(p) {
  form.value.llm_base_url = p.base
  if (p.model) form.value.llm_model = p.model
}

function openOnboarding() {
  window.dispatchEvent(new CustomEvent('gt-open-onboarding'))
}

function exportDiagnostics() {
  api.download('/api/diagnostics/export', 'translator-diagnostics.zip')
}

function clearApiKey() {
  clearApiKeyRequested.value = true
  apiKeySet.value = false
  form.value.llm_api_key = ''
  ElMessage.info(t('保存设置后将清除已存储的 API Key'))
}

function settingsPayload() {
  // 数组字段后端存为逗号分隔字符串
  const payload = {
    ...form.value,
    skip_kinds: (form.value.skip_kinds || []).join(','),
    qa_disabled_rules: (form.value.qa_disabled_rules || []).join(','),
    fallback_enabled: form.value.fallback_enabled ? '1' : '0',
    fallback_providers: (form.value.fallback_providers || []).join(','),
  }
  if (clearApiKeyRequested.value && !payload.llm_api_key) {
    payload.clear_llm_api_key = true
  }
  return payload
}

async function save() {
  saving.value = true
  try {
    const r = await api.put('/api/settings', { settings: settingsPayload() })
    apiKeySet.value = Boolean(r.llm_api_key_set)
    apiKeyMasked.value = r.llm_api_key_masked || ''
    secretStorage.value = r.secret_storage || 'file'
    clearApiKeyRequested.value = false
    form.value.llm_api_key = ''
    ElMessage.success(t('已保存'))
  } finally {
    saving.value = false
  }
}

async function test() {
  testing.value = true
  try {
    const r = await api.post('/api/settings/test', { settings: settingsPayload() })
    if (r.ok) {
      ElNotification({ title: t('连接成功'), message: t('耗时 {0}ms，样例译文：{1}', [r.latency_ms, r.sample]), type: 'success' })
    } else {
      ElNotification({ title: t('连接失败'), message: r.error, type: 'error', duration: 0 })
    }
  } finally {
    testing.value = false
  }
}

async function testFallback() {
  testingFallback.value = true
  try {
    const r = await api.post('/api/settings/test-fallback', { settings: settingsPayload() })
    const lines = (r.results || []).map((x) =>
      `${x.provider}: ${x.ok ? `OK ${x.latency_ms}ms · ${x.sample}` : t('失败 {0}', [x.error])}`)
    ElNotification({
      title: r.ok ? t('免费接口可用') : t('免费接口不可用'),
      message: lines.join('\n') || r.error || t('没有启用的接口'),
      type: r.ok ? 'success' : 'error',
      duration: 0,
    })
  } finally {
    testingFallback.value = false
  }
}

onMounted(async () => {
  const cfg = await api.get('/api/settings')
  defaultPrompt.value = cfg.default_system_prompt || ''
  apiKeySet.value = Boolean(cfg.llm_api_key_set)
  apiKeyMasked.value = cfg.llm_api_key_masked || ''
  secretStorage.value = cfg.secret_storage || 'file'
  for (const k of Object.keys(form.value)) {
    if (k === 'skip_kinds' || k === 'qa_disabled_rules' || k === 'fallback_enabled' || k === 'fallback_providers' || k === 'llm_api_key') continue
    if (cfg[k] !== undefined && cfg[k] !== '') {
      form.value[k] = ['llm_temperature', 'batch_size', 'concurrency', 'qa_max_length_ratio'].includes(k)
        ? Number(cfg[k]) : cfg[k]
    }
  }
  form.value.skip_kinds = (cfg.skip_kinds || '').split(',').map((s) => s.trim()).filter(Boolean)
  form.value.qa_disabled_rules = (cfg.qa_disabled_rules || '').split(',').map((s) => s.trim()).filter(Boolean)
  form.value.fallback_enabled = cfg.fallback_enabled !== '0'
  form.value.fallback_providers = (cfg.fallback_providers || 'bing,mymemory,google')
    .split(',').map((s) => s.trim()).filter(Boolean)
})
</script>
