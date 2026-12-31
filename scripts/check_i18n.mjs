#!/usr/bin/env node
// Check Phase A frontend i18n: every $t/t key referenced in core views/components
// exists in zh-CN / en / ja dictionaries; en/ja must not equal the Chinese source key.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const SRC = path.join(ROOT, 'frontend', 'src')
const FILES = [
  'api.js',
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

// --raw：列出前端源码里没包 t() 的中文字面量（诊断用，也是防回归的粗筛）
if (process.argv.includes('--raw')) {
  const walk = (dir) =>
    fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
      const p = path.join(dir, e.name)
      if (e.isDirectory()) return /[/\\](locales|help)$/.test(p) ? [] : walk(p)
      return /\.(vue|js)$/.test(e.name) && path.basename(p) !== 'i18n.js' ? [p] : []
    })
  const raw = []
  for (const file of walk(SRC)) {
    let inPre = false
    fs.readFileSync(file, 'utf8').split('\n').forEach((line, i) => {
      const rel = path.relative(SRC, file)
      if (/<pre class="fmt">/.test(line)) inPre = true
      const trimmed = line.trim()
      const isComment = /^(\/\/|\/\*|\*|<!--)/.test(trimmed) || /\/\/\s*[^']*[\u4e00-\u9fff]/.test(line.split("'")[0])
      if (!inPre && !isComment && /[\u4e00-\u9fff]/.test(line)) {
        // 先抹掉 t()/$t()/L() 已包裹的首参，避免其内部的引号被二次误报
        const scan = line.replace(
          /(?:\$t|\bL|\bt)\(\s*(['"`])(?:\\.|(?!\1)[\s\S])*\1/g,
          (m) => ' '.repeat(m.length),
        )
        const re = /['"`]((?:\\.|[^'"`])*[\u4e00-\u9fff](?:\\.|[^'"`])*)['"`]/g
        let m
        while ((m = re.exec(scan))) {
          const before = scan.slice(Math.max(0, m.index - 4), m.index)
          if (!/(?:\$t|t|L)\($/.test(before)) raw.push(`${rel}:${i + 1}  ${m[1].slice(0, 60)}`)
        }
      }
      if (/<\/pre>/.test(line)) inPre = false
    })
  }
  if (raw.length) {
    console.error(`\n未包 t() 的中文字面量 ${raw.length} 处：\n` + raw.join('\n'))
    process.exit(1)
  }
  console.log('\n--raw OK: 没有未包装的中文字面量')
}
