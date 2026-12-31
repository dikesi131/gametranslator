import { reactive } from 'vue'
import zhCN from './i18n/locales/zh-CN.js'
import en from './i18n/locales/en.js'
import ja from './i18n/locales/ja.js'

const STORAGE_KEY = 'gt_ui_language'
const messages = { 'zh-CN': zhCN, en, ja }

let initial = 'zh-CN'
try {
  const saved = window.localStorage.getItem(STORAGE_KEY)
  if (saved && messages[saved]) {
    initial = saved
  } else {
    // 未手动选择过时跟随浏览器语言；其余语言仍默认中文
    const nav = (navigator.language || '').toLowerCase()
    if (nav.startsWith('en')) initial = 'en'
    else if (nav.startsWith('ja')) initial = 'ja'
  }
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
  // 重新加载以刷新在模块/初始化阶段生成的标签常量（如状态枚举）
  try {
    window.location.reload()
  } catch { /* ignore */ }
}

export function getLocale() {
  return i18n.locale
}

export function t(key, params = {}) {
  const dict = messages[i18n.locale] || zhCN
  let text = dict[key]
  if (text === undefined) text = en[key] ?? zhCN[key] ?? key
  for (const [k, v] of Object.entries(params || {})) {
    text = text.replaceAll(`{${k}}`, String(v))
  }
  return text
}
