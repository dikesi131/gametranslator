#!/usr/bin/env node
// Check Phase A frontend i18n: every $t/t key referenced in core views/components
// exists in zh-CN / en / ja dictionaries; en/ja must not equal the Chinese source key.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const SRC = path.join(ROOT, 'frontend', 'src')
const FILES = [
  'components/CheatDialog.vue',
  'components/ImportDialog.vue',
  'components/NamesDialog.vue',
  'components/InjectHistoryDialog.vue',
  'components/QaPanel.vue',
  'components/ProjectOverview.vue',
  'components/TaskCenter.vue',
  'components/OnboardingWizard.vue',
  'views/Projects.vue',
  'views/Workbench.vue',
  'views/Settings.vue',
  'views/Glossary.vue',
  'views/Library.vue',
]

function loadLocale(name) {
  const raw = fs.readFileSync(path.join(SRC, 'i18n', 'locales', `${name}.js`), 'utf8')
  return JSON.parse(raw.slice(raw.indexOf('export default ') + 'export default '.length))
}
const locales = {
  'zh-CN': loadLocale('zh-CN'),
  en: loadLocale('en'),
  ja: loadLocale('ja'),
}

function unescapeJs(raw) {
  return raw
    .replace(/\\'/g, "'")
    .replace(/\\\\/g, '\\')
    .replace(/\\n/g, '\n')
    .replace(/\\r/g, '\r')
}

const referenced = new Set()
for (const rel of FILES) {
  const text = fs.readFileSync(path.join(SRC, rel), 'utf8')
  const re = /(?:\$t|\bt)\(\s*'((?:\\.|[^'])*)'/g
  let m
  while ((m = re.exec(text))) referenced.add(unescapeJs(m[1]))
}
const missing = []
const untranslated = []
const cjk = /[\u4e00-\u9fff]/
for (const key of [...referenced].sort()) {
  for (const [lang, dict] of Object.entries(locales)) {
    if (!(key in dict) || !dict[key]) missing.push(`${lang}: ${JSON.stringify(key)}`)
  }
  if (cjk.test(key) && locales.en[key] === key) {
    untranslated.push(`en: ${JSON.stringify(key)}`)
  }
}
if (missing.length) {
  console.error('Missing i18n keys:\n' + missing.join('\n'))
  process.exit(1)
}
if (untranslated.length) {
  console.error('Untranslated i18n keys:\n' + untranslated.join('\n'))
  process.exit(1)
}
console.log(`i18n check OK: ${referenced.size} keys across ${FILES.length} files`)
