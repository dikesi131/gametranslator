import { reactive } from 'vue'

const STORAGE_KEY = 'gt_ui_language'

const messages = {
  'zh-CN': {
    'nav.projects': '游戏项目',
    'nav.library': '游戏库',
    'nav.glossary': '术语表',
    'nav.settings': '设置',
    'nav.help': '帮助手册',
    'app.title': '汉化工作台',
    'app.language': '界面语言',
    'tasks.title': '后台任务',
    'tasks.running': '运行中 {count} 个 · 最近 {total} 个',
    'tasks.empty': '暂无任务',
    'tasks.refresh': '刷新',
    'tasks.cancel': '取消',
    'tasks.failed': '失败',
    'tasks.queued': '排队中',
    'tasks.runningOne': '运行中',
    'tasks.succeeded': '已完成',
    'tasks.cancelled': '已取消',
    'onboarding.title': '欢迎使用 Game Translator',
    'onboarding.step.welcome': '欢迎',
    'onboarding.step.llm': '翻译模型',
    'onboarding.step.tools': '外部工具',
    'onboarding.step.done': '完成',
    'onboarding.next': '下一步',
    'onboarding.prev': '上一步',
    'onboarding.skip': '稍后完成',
    'onboarding.test': '测试连接',
    'onboarding.ready': '准备就绪',
    'onboarding.start': '完成并开始',
    'settings.title': '设置',
    'settings.wizard': '首次启动向导',
    'settings.diagnostics': '导出诊断包',
    'settings.test': '测试连接',
    'settings.save': '保存',
    'overview.title': '项目流程',
    'overview.step.extract': '1. 提取',
    'overview.step.translate': '2. 翻译',
    'overview.step.review': '3. 校对',
    'overview.step.qa': '4. 质量检查',
    'overview.step.inject': '5. 回填',
    'workbench.qa': '质量检查',
    'workbench.replace': '查找替换',
    'workbench.history': '回填记录',
    'workbench.exportCsv': '导出 CSV',
  },
  en: {
    'nav.projects': 'Projects',
    'nav.library': 'Game Library',
    'nav.glossary': 'Glossary',
    'nav.settings': 'Settings',
    'nav.help': 'Help',
    'app.title': 'Localization Workbench',
    'app.language': 'Language',
    'tasks.title': 'Background Tasks',
    'tasks.running': '{count} running · {total} recent',
    'tasks.empty': 'No tasks',
    'tasks.refresh': 'Refresh',
    'tasks.cancel': 'Cancel',
    'tasks.failed': 'Failed',
    'tasks.queued': 'Queued',
    'tasks.runningOne': 'Running',
    'tasks.succeeded': 'Done',
    'tasks.cancelled': 'Cancelled',
    'onboarding.title': 'Welcome to Game Translator',
    'onboarding.step.welcome': 'Welcome',
    'onboarding.step.llm': 'LLM',
    'onboarding.step.tools': 'Tools',
    'onboarding.step.done': 'Done',
    'onboarding.next': 'Next',
    'onboarding.prev': 'Back',
    'onboarding.skip': 'Finish later',
    'onboarding.test': 'Test connection',
    'onboarding.ready': 'Ready',
    'onboarding.start': 'Finish & start',
    'settings.title': 'Settings',
    'settings.wizard': 'Setup Wizard',
    'settings.diagnostics': 'Export Diagnostics',
    'settings.test': 'Test connection',
    'settings.save': 'Save',
    'overview.title': 'Project Workflow',
    'overview.step.extract': '1. Extract',
    'overview.step.translate': '2. Translate',
    'overview.step.review': '3. Review',
    'overview.step.qa': '4. QA',
    'overview.step.inject': '5. Inject',
    'workbench.qa': 'QA Check',
    'workbench.replace': 'Find & Replace',
    'workbench.history': 'Inject History',
    'workbench.exportCsv': 'Export CSV',
  },
  ja: {
    'nav.projects': 'ゲームプロジェクト',
    'nav.library': 'ゲームライブラリ',
    'nav.glossary': '用語集',
    'nav.settings': '設定',
    'nav.help': 'ヘルプ',
    'app.title': 'ローカライズ作業台',
    'app.language': '表示言語',
    'tasks.title': 'バックグラウンドタスク',
    'tasks.running': '実行中 {count} 件 · 最近 {total} 件',
    'tasks.empty': 'タスクはありません',
    'tasks.refresh': '更新',
    'tasks.cancel': 'キャンセル',
    'tasks.failed': '失敗',
    'tasks.queued': '待機中',
    'tasks.runningOne': '実行中',
    'tasks.succeeded': '完了',
    'tasks.cancelled': 'キャンセル済み',
    'onboarding.title': 'Game Translator へようこそ',
    'onboarding.step.welcome': 'ようこそ',
    'onboarding.step.llm': '翻訳モデル',
    'onboarding.step.tools': '外部ツール',
    'onboarding.step.done': '完了',
    'onboarding.next': '次へ',
    'onboarding.prev': '戻る',
    'onboarding.skip': '後で設定',
    'onboarding.test': '接続テスト',
    'onboarding.ready': '準備完了',
    'onboarding.start': '完了して開始',
    'settings.title': '設定',
    'settings.wizard': '初期設定ウィザード',
    'settings.diagnostics': '診断パッケージを出力',
    'settings.test': '接続テスト',
    'settings.save': '保存',
    'overview.title': 'プロジェクト進行',
    'overview.step.extract': '1. 抽出',
    'overview.step.translate': '2. 翻訳',
    'overview.step.review': '3. 校正',
    'overview.step.qa': '4. 品質チェック',
    'overview.step.inject': '5. 書き戻し',
    'workbench.qa': '品質チェック',
    'workbench.replace': '検索と置換',
    'workbench.history': '書き戻し履歴',
    'workbench.exportCsv': 'CSV 書き出し',
  },
}

let initial = 'zh-CN'
try {
  const saved = window.localStorage.getItem(STORAGE_KEY)
  if (saved && messages[saved]) initial = saved
} catch { /* ignore */ }

export const i18n = reactive({ locale: initial })

export const localeOptions = [
  { value: 'zh-CN', label: '简体中文' },
  { value: 'en', label: 'English' },
  { value: 'ja', label: '日本語' },
]

export function setLocale(locale) {
  if (!messages[locale]) return
  i18n.locale = locale
  try {
    window.localStorage.setItem(STORAGE_KEY, locale)
  } catch { /* ignore */ }
}

export function t(key, params = {}) {
  const dict = messages[i18n.locale] || messages['zh-CN']
  let text = dict[key] ?? messages['zh-CN'][key] ?? key
  for (const [k, v] of Object.entries(params || {})) {
    text = text.replaceAll(`{${k}}`, String(v))
  }
  return text
}
