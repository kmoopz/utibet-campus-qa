const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/+$/, '')

export class ApiError extends Error {
  constructor(message, status = 0, code = 'REQUEST_FAILED') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function parseErrorBody(payload, status) {
  const error = payload?.error
  if (error && typeof error === 'object') {
    return new ApiError(error.message || `HTTP ${status}`, status, error.code || `HTTP_${status}`)
  }
  if (typeof payload?.detail === 'string') {
    return new ApiError(payload.detail, status, `HTTP_${status}`)
  }
  return new ApiError(`请求失败（HTTP ${status}）`, status, `HTTP_${status}`)
}

export async function apiRequest(path, options = {}) {
  const headers = { Accept: 'application/json', ...(options.headers || {}) }
  let body
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: options.method || 'GET',
      headers,
      body,
      signal: options.signal,
    })
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError('无法连接后端服务，请确认 FastAPI 已启动。', 0, 'NETWORK')
  }
  if (!response.ok) {
    let payload = null
    try {
      payload = await response.json()
    } catch (error) {
      payload = null
    }
    throw parseErrorBody(payload, response.status)
  }
  if (response.status === 204) return null
  return response.json()
}

function dispatchFrame(frame, onEvent) {
  if (!frame || frame.startsWith(':')) return
  let event = 'message'
  const dataLines = []
  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
  }
  if (!dataLines.length) return
  const raw = dataLines.join('\n')
  let data = raw
  try {
    data = JSON.parse(raw)
  } catch (error) {
    // Keep the raw string for unknown events.
  }
  onEvent(event, data)
}

export async function streamChat(payload, onEvent, signal) {
  let response
  try {
    response = await fetch(`${API_BASE}/api/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(payload),
      signal,
    })
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError('无法连接后端服务，请确认 FastAPI 已启动。', 0, 'NETWORK')
  }
  if (!response.ok) {
    let data = null
    try {
      data = await response.json()
    } catch (error) {
      data = null
    }
    throw parseErrorBody(data, response.status)
  }
  if (!response.body) throw new ApiError('浏览器不支持流式响应。', 0, 'NO_STREAM')
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const frame = buffer.slice(0, boundary).replace(/\r/g, '')
        buffer = buffer.slice(boundary + 2)
        dispatchFrame(frame, onEvent)
        boundary = buffer.indexOf('\n\n')
      }
    }
    if (buffer.trim()) dispatchFrame(buffer.replace(/\r/g, ''), onEvent)
  } finally {
    reader.cancel().catch(() => {})
  }
}

export function adminHeaders(token) {
  return token ? { 'x-admin-token': token } : {}
}
