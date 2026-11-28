<template>
  <div class="message-row" :class="message.role">
    <div class="message-avatar">{{ isAssistant ? 'AI' : '你' }}</div>
    <div class="message-body">
      <div v-if="isAssistant" class="message-meta">
        <span class="intent-pill" :class="{ neutral: !message.intent }">
          {{ message.intent?.label || (message.streaming ? '正在理解问题' : '校园问答') }}
        </span>
        <span v-if="message.answer_state_label" class="state-pill" :class="stateClass">
          {{ message.answer_state_label }}
        </span>
        <span v-if="message.confidence != null" class="confidence">
          置信度 {{ Math.round(message.confidence * 100) }}%
        </span>
        <span v-if="message.model" class="confidence">
          {{ message.model }} · T={{ Number(message.temperature ?? 0).toFixed(1) }}
        </span>
        <span v-if="message.latency_ms" class="confidence">{{ message.latency_ms }} ms</span>
        <span v-if="message.streaming" class="confidence">检索/生成中…</span>
      </div>

      <div v-if="isAssistant" class="message-content" :class="{ streaming: message.streaming }">
        <div v-if="message.content" class="markdown" v-html="renderedHtml" @click="onContentClick"></div>
        <span v-else-if="message.streaming" class="thinking">
          <span class="spinner" aria-hidden="true"></span>
          正在检索制度条款并核对版本/权限…
        </span>
        <span v-else>抱歉，这次没有生成有效回答，请补充条件后重试，或咨询所在学院。</span>
      </div>
      <div v-else class="message-content">{{ message.content }}</div>

      <div v-if="message.warning" class="warning-note">{{ message.warning }}</div>

      <div v-if="isAssistant && message.missing?.length" class="warning-note">
        缺少必要条件：{{ message.missing.map(missingLabel).join('、') }}。补充后可以给出更准确的依据。
      </div>

      <div v-if="isAssistant && message.needs_human" class="human-note">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.7"/>
          <path d="M12 7.5v5.5M12 16.3h.01" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>
        </svg>
        <span>
          这条问题建议向所在学院或业务部门核实。
          <template v-if="showSupportPhone">电话 {{ meta.support_phone }}</template>
          <template v-if="showSupportEmail"> / 邮箱 {{ meta.support_email }}</template>
        </span>
      </div>

      <details v-if="isAssistant && message.trace?.length" class="message-trace">
        <summary>查看 LangGraph 执行轨迹</summary>
        <div>{{ message.trace.join(' → ') }}</div>
      </details>

      <div v-if="isAssistant && message.id" class="message-actions">
        <button
          v-if="message.citations?.length"
          class="action-btn"
          type="button"
          @click="$emit('open-citation', message.citations[0])"
        >
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M5 4h10l4 4v12H5V4Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>
            <path d="M9 11h6M9 14.5h4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
          </svg>
          依据 {{ message.citations.length }} 条
        </button>
        <button
          class="action-btn"
          :class="{ active: message.feedback?.rating === 1 }"
          type="button"
          title="这个回答有帮助"
          @click="rate(1)"
        >
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M7 10.5V20H4v-9.5h3Zm0 0 3.6-7.2c.5-1 1.9-.8 2.2.3l.7 4.1h4.2c1.2 0 2 1.1 1.8 2.2l-1.3 6.6A2 2 0 0 1 16.3 20H7V10.5Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>
          </svg>
          有帮助
        </button>
        <button
          class="action-btn"
          :class="{ active: message.feedback?.rating === -1 }"
          type="button"
          title="这个回答还需要改进"
          @click="rate(-1)"
        >
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M17 13.5V4h3v9.5h-3Zm0 0-3.6 7.2c-.5 1-1.9.8-2.2-.3l-.7-4.1H6.3c-1.2 0-2-1.1-1.8-2.2l1.3-6.6A2 2 0 0 1 7.7 4H17v9.5Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>
          </svg>
          需改进
        </button>
        <button
          v-if="message.feedback"
          class="action-btn"
          type="button"
          @click="openFeedbackNote"
        >
          已反馈
        </button>
      </div>

      <div v-if="isAssistant && message.followups?.length" class="followups">
        <span class="confidence" style="margin-right: 2px">继续问：</span>
        <button
          v-for="question in message.followups"
          :key="question"
          class="followup"
          type="button"
          @click="$emit('ask', question)"
        >
          {{ question }}
        </button>
      </div>

      <div v-if="isAssistant && message.citations?.length" class="inline-cites">
        <button
          v-for="citation in message.citations"
          :key="`inline-${citation.marker}`"
          class="inline-cite"
          type="button"
          @click="$emit('open-citation', citation)"
        >
          <span>{{ citation.marker }}</span>
          {{ citation.article || citation.heading || citation.title }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

const props = defineProps({
  message: { type: Object, required: true },
  meta: { type: Object, default: null },
})
const emit = defineEmits(['ask', 'open-citation', 'feedback'])

marked.setOptions({ gfm: true, breaks: true })

const isAssistant = computed(() => props.message.role === 'assistant')

const stateClass = computed(() => {
  const state = props.message.answer_state || props.message.structured?.answer_state || ''
  return {
    'state-sufficient': state === 'sufficient',
    'state-missing': state === 'condition_missing',
    'state-conflict': state === 'conflict',
    'state-empty': state === 'no_evidence',
  }
})

const showSupportPhone = computed(() => Boolean(props.meta?.support_phone && !props.meta.support_phone.includes('0000')))
const showSupportEmail = computed(() => Boolean(props.meta?.support_email && !props.meta.support_email.startsWith('xxzx@example')))

function missingLabel(key) {
  return { campus: '校区', audience: '受众群体' }[key] || key
}

const renderedHtml = computed(() => {
  if (!isAssistant.value || !props.message.content) return ''
  const parsed = marked.parse(props.message.content)
  const clean = DOMPurify.sanitize(parsed, { USE_PROFILES: { html: true } })
  const container = document.createElement('div')
  container.innerHTML = clean
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT)
  const nodes = []
  while (walker.nextNode()) {
    const node = walker.currentNode
    if (node.parentElement?.closest('code, pre')) continue
    if (!/\[\d{1,2}\]/.test(node.nodeValue || '')) continue
    nodes.push(node)
  }
  for (const node of nodes) {
    const text = node.nodeValue || ''
    const fragment = document.createDocumentFragment()
    let lastIndex = 0
    for (const match of text.matchAll(/\[(\d{1,2})\]/g)) {
      const index = match.index ?? 0
      if (index > lastIndex) fragment.appendChild(document.createTextNode(text.slice(lastIndex, index)))
      const button = document.createElement('button')
      button.type = 'button'
      button.className = 'cite-ref'
      button.dataset.marker = match[1]
      button.textContent = match[0]
      fragment.appendChild(button)
      lastIndex = index + match[0].length
    }
    if (lastIndex < text.length) fragment.appendChild(document.createTextNode(text.slice(lastIndex)))
    node.parentNode?.replaceChild(fragment, node)
  }
  return container.innerHTML
})

function onContentClick(event) {
  const target = event.target.closest('.cite-ref')
  if (!target) return
  const marker = Number(target.dataset.marker)
  const citation = (props.message.citations || []).find((item) => Number(item.marker) === marker)
  if (citation) emit('open-citation', citation)
}

function rate(rating) {
  let comment = ''
  if (rating < 0) {
    const answer = window.prompt('可选：告诉我们哪里需要改进（取消则直接提交）', '')
    if (answer === null) {
      comment = ''
    } else {
      comment = answer.trim()
    }
  }
  emit('feedback', { messageId: props.message.id, rating, comment })
}

function openFeedbackNote() {
  const feedback = props.message.feedback
  if (feedback?.comment) window.alert(`你的反馈：${feedback.comment}`)
  else window.alert('感谢反馈，我们会持续改进。')
}
</script>
