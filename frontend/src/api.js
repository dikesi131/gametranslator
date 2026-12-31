import { ElMessage } from 'element-plus'
import { i18n, t } from './i18n'

const TOKEN_KEY = 'gt_api_token'

function captureToken() {
  if (typeof window === 'undefined') return ''
  try {
    const rawHash = window.location.hash.startsWith('#')
      ? window.location.hash.slice(1)
      : window.location.hash
    if (!rawHash) return window.sessionStorage.getItem(TOKEN_KEY) || ''
    const qIndex = rawHash.indexOf('?')
    const pathPart = qIndex >= 0 ? rawHash.slice(0, qIndex) : rawHash
    const queryPart = qIndex >= 0 ? rawHash.slice(qIndex + 1) : ''
    const params = new URLSearchParams(queryPart)
    const incoming = params.get('token')
    if (incoming) {
      window.sessionStorage.setItem(TOKEN_KEY, incoming)
      params.delete('token')
      const rest = params.toString()
      const newHash = '#' + (pathPart || '/') + (rest ? `?${rest}` : '')
      const url = new URL(window.location.href)
      window.history.replaceState(null, '', url.pathname + url.search + newHash)
    }
    return window.sessionStorage.getItem(TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

const token = captureToken()

function authHeaders(extra = {}) {
  return {
    ...(token ? { 'X-GT-Token': token } : {}),
    'X-GT-Locale': i18n.locale,
    'Accept-Language': i18n.locale,
    ...extra,
  }
}

async function errorMessage(res) {
  let msg = `${res.status} ${res.statusText}`
  try {
    const j = await res.json()
    if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
  } catch { /* ignore */ }
  return msg
}

async function handleRes(res) {
  if (!res.ok) {
    const msg = await errorMessage(res)
    ElMessage.error(msg)
    const err = new Error(msg)
    // 状态码是稳定契约，前端判断分支只认它，不去匹配消息文本（消息会随界面语言变）
    err.status = res.status
    throw err
  }
  const ct = res.headers.get('content-type') || ''
  return ct.includes('json') ? res.json() : res.text()
}

function filenameFromDisposition(header) {
  if (!header) return ''
  const m = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (m) return decodeURIComponent(m[1])
  const m2 = /filename="?([^";]+)"?/i.exec(header)
  return m2 ? m2[1] : ''
}

async function download(url, fallbackName = 'download') {
  let res
  try {
    res = await fetch(url, { headers: authHeaders() })
  } catch (e) {
    ElMessage.error(t('网络错误') + ': ' + e.message)
    throw e
  }
  if (!res.ok) {
    const msg = await errorMessage(res)
    ElMessage.error(msg)
    throw new Error(msg)
  }
  const blob = await res.blob()
  const name = filenameFromDisposition(res.headers.get('content-disposition')) || fallbackName
  const objectUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = objectUrl
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
}

async function request(url, opts = {}) {
  let res
  try {
    res = await fetch(url, {
      method: opts.method || 'GET',
      headers: authHeaders(
        opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    })
  } catch (e) {
    ElMessage.error(t('网络错误') + ': ' + e.message)
    throw e
  }
  return handleRes(res)
}

async function upload(url, formData) {
  let res
  try {
    // 不设置 Content-Type，由浏览器自动携带 multipart boundary
    res = await fetch(url, { method: 'POST', headers: authHeaders(), body: formData })
  } catch (e) {
    ElMessage.error(t('网络错误') + ': ' + e.message)
    throw e
  }
  return handleRes(res)
}

export const api = {
  get: (u) => request(u),
  post: (u, body) => request(u, { method: 'POST', body: body ?? {} }),
  put: (u, body) => request(u, { method: 'PUT', body: body ?? {} }),
  patch: (u, body) => request(u, { method: 'PATCH', body: body ?? {} }),
  del: (u) => request(u, { method: 'DELETE' }),
  upload,
  download,
}
