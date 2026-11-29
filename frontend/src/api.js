import { ElMessage } from 'element-plus'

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
      headers: opts.body !== undefined ? { 'Content-Type': 'application/json' } : {},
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
    res = await fetch(url, { method: 'POST', body: formData })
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
}
