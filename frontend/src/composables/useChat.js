import { computed, reactive, ref } from 'vue'
import { apiRequest, streamChat } from '../api'

function getUserId() {
  try {
    let value = localStorage.getItem('smartqa-user')
    if (!value) {
      value = `web-${crypto.randomUUID ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10)}`
      localStorage.setItem('smartqa-user', value)
    }
    return value
  } catch (error) {
    return 'anonymous'
  }
}

function mapMessage(message) {
  const structured = message.structured || {}
  return {
    id: message.id,
    role: message.role,
    content: message.content || '',
    intent: message.intent
      ? {
          intent: message.intent,
          label: message.intent_label || message.intent,
          confidence: message.confidence,
          method: structured.intent?.method || 'stored',
        }
      : null,
    citations: message.citations || [],
    followups: structured.followups || [],
    needs_human: Boolean(message.needs_human),
    confidence: message.confidence ?? structured.confidence ?? null,
    structured,
    answer_state: structured.answer_state || message.answer_state || null,
    answer_state_label: structured.answer_state_label || null,
    trace: structured.trace || [],
    missing: structured.missing || [],
    conflict: structured.conflict || '',
    model: message.model || structured.model || '',
    model_id: structured.model_id || '',
    temperature: message.temperature ?? structured.temperature ?? null,
    feedback: message.feedback || null,
    created_at: message.created_at,
    streaming: false,
  }
}

export function useChat() {
  const userId = getUserId()
  const sessions = ref([])
  const activeSessionId = ref(null)
  const messages = ref([])
  const streaming = ref(false)
  const loadingSession = ref(false)
  const error = ref('')
  const lastLatency = ref(0)
  const options = reactive({
    model: '',
    temperature: 0.2,
    role: '师生用户',
    campus: '新校区',
    audience: '本科生',
  })
  let controller = null

  const currentAssistant = computed(() => {
    for (let index = messages.value.length - 1; index >= 0; index -= 1) {
      if (messages.value[index].role === 'assistant') return messages.value[index]
    }
    return null
  })

  const lastCitations = computed(() => {
    const assistant = currentAssistant.value
    return assistant?.citations || []
  })

  function setMeta(meta) {
    if (!meta) return
    if (!options.model) options.model = meta.default_model || meta.models?.find((item) => item.available)?.id || ''
    if (typeof meta.temperature?.default === 'number') options.temperature = meta.temperature.default
  }

  async function loadSessions() {
    try {
      sessions.value = await apiRequest(`/api/sessions?user_id=${encodeURIComponent(userId)}&limit=30`)
    } catch (failure) {
      error.value = failure.message
    }
  }

  async function selectSession(sessionId) {
    if (streaming.value) stop()
    loadingSession.value = true
    error.value = ''
    try {
      const detail = await apiRequest(`/api/sessions/${sessionId}`)
      activeSessionId.value = sessionId
      messages.value = (detail.messages || []).map(mapMessage)
      lastLatency.value = 0
    } catch (failure) {
      error.value = failure.message
    } finally {
      loadingSession.value = false
    }
  }

  function newChat() {
    if (streaming.value) stop()
    activeSessionId.value = null
    messages.value = []
    error.value = ''
    lastLatency.value = 0
  }

  async function deleteSession(sessionId) {
    try {
      await apiRequest(`/api/sessions/${sessionId}`, { method: 'DELETE' })
      if (activeSessionId.value === sessionId) newChat()
      await loadSessions()
    } catch (failure) {
      error.value = failure.message
    }
  }

  function stop() {
    controller?.abort()
    controller = null
    streaming.value = false
    const assistant = currentAssistant.value
    if (assistant && assistant.streaming) {
      assistant.streaming = false
      assistant.stopped = true
      if (!assistant.content) assistant.content = '（已停止生成）'
    }
  }

  async function send(text) {
    const message = String(text || '').trim()
    if (!message || streaming.value) return
    error.value = ''
    const assistant = reactive({
      role: 'assistant',
      content: '',
      intent: null,
      citations: [],
      followups: [],
      needs_human: false,
      confidence: null,
      structured: null,
      answer_state: null,
      answer_state_label: null,
      trace: [],
      missing: [],
      conflict: '',
      model: '',
      model_id: '',
      temperature: options.temperature,
      feedback: null,
      streaming: true,
      stopped: false,
      started_at: Date.now(),
      latency_ms: 0,
    })
    messages.value.push({ role: 'user', content: message, created_at: new Date().toISOString() })
    messages.value.push(assistant)
    streaming.value = true
    controller = new AbortController()

    try {
      await streamChat(
        {
          message,
          session_id: activeSessionId.value || undefined,
          user_id: userId,
          channel: 'web',
          model: options.model || undefined,
          temperature: options.temperature,
          role: options.role,
          campus: options.campus,
          audience: options.audience,
        },
        (event, data) => {
          if (event === 'meta') {
            if (data.session_id) activeSessionId.value = data.session_id
            assistant.model = data.model || ''
            assistant.model_id = data.model_id || ''
            assistant.temperature = data.temperature
          } else if (event === 'graph') {
            assistant.trace = data.trace || [...assistant.trace, data.label || data.node]
          } else if (event === 'intent') {
            assistant.intent = data
          } else if (event === 'delta') {
            assistant.content += data.text || ''
          } else if (event === 'warning') {
            assistant.warning = data.message || ''
          } else if (event === 'citations') {
            assistant.citations = data.citations || []
          } else if (event === 'structured') {
            assistant.structured = data
            // The server renumbers citation markers in the order they appear.
            // Replace the streamed text once at the end so the inline badges
            // and the citation rail always agree.
            if (typeof data.answer === 'string' && data.answer) assistant.content = data.answer
            assistant.citations = data.citations || assistant.citations
            assistant.followups = data.followups || []
            assistant.needs_human = Boolean(data.needs_human)
            assistant.confidence = data.confidence
            assistant.intent = data.intent || assistant.intent
            assistant.answer_state = data.answer_state
            assistant.answer_state_label = data.answer_state_label
            assistant.trace = data.trace || assistant.trace
            assistant.missing = data.missing || []
            assistant.conflict = data.conflict || ''
            assistant.model = data.model || assistant.model
            assistant.model_id = data.model_id || assistant.model_id
            assistant.temperature = data.temperature ?? assistant.temperature
          } else if (event === 'done') {
            assistant.id = data.message_id
            assistant.latency_ms = data.latency_ms || 0
            lastLatency.value = assistant.latency_ms
            assistant.streaming = false
          } else if (event === 'error') {
            error.value = data.message || '对话失败'
            assistant.streaming = false
            assistant.error = data.message || '对话失败'
            if (!assistant.content) assistant.content = `抱歉，生成失败：${data.message || '未知错误'}`
          }
        },
        controller.signal,
      )
      if (!assistant.content) {
        assistant.content = '抱歉，这次没有生成有效回答，请补充校区/受众条件后重试，或咨询所在学院。'
      }
    } catch (failure) {
      if (failure?.name === 'AbortError') {
        assistant.stopped = true
      } else {
        error.value = failure.message || String(failure)
        assistant.error = error.value
        if (!assistant.content) assistant.content = `抱歉，生成失败：${error.value}`
      }
    } finally {
      assistant.streaming = false
      streaming.value = false
      controller = null
      if (activeSessionId.value) void loadSessions()
    }
  }

  async function submitFeedback(messageId, rating, comment = '') {
    if (!messageId) return
    try {
      const feedback = await apiRequest(`/api/messages/${messageId}/feedback`, {
        method: 'POST',
        body: { rating, comment: comment || undefined, reason: rating > 0 ? 'helpful' : 'not_helpful' },
      })
      const message = messages.value.find((item) => item.id === messageId)
      if (message) message.feedback = feedback
    } catch (failure) {
      error.value = failure.message
    }
  }

  return {
    userId,
    sessions,
    activeSessionId,
    messages,
    streaming,
    loadingSession,
    error,
    lastLatency,
    options,
    setMeta,
    currentAssistant,
    lastCitations,
    loadSessions,
    selectSession,
    newChat,
    deleteSession,
    send,
    stop,
    submitFeedback,
  }
}
