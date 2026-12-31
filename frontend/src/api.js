import { ElMessage } from 'element-plus'

const TOKEN_KEY = 'gt_api_token'

function captureToken() {
  if (typeof window === 'undefined') return ''
  try {
    const url = new URL(window.location.href)
    const incoming = url.searchParams.get('token')
    if (incoming) {
      window.sessionStorage.setItem(TOKEN_KEY, incoming)
      url.searchParams.delete('token')
      window.history.replaceState(null, '', url.pathname + url.search + url.hash)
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
    ...extra,
  }
}

export function authUrl(url) {
  if (!token) return url
  const sep = url.includes('?') ? '&' : '?'
  return `${url}${sep}token=${encodeURIComponent(token)}`
}

async function handleRes(res) {
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`
    try {
      const j = await res.json()
      if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch { /* ignore */ }
    ElMessage.error(msg)
    throw new Error(msg)
  }
  const ct = res.headers.get('content-type') || ''
  return ct.includes('json') ? res.json() : res.text()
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
    ElMessage.error('网络错误: ' + e.message)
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
    ElMessage.error('网络错误: ' + e.message)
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
  authUrl,
}
