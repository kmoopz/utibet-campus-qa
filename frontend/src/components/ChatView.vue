<template>
  <div class="chat-page">
    <section class="chat-column">
      <div class="chat-toolbar" aria-label="模型与检索条件">
        <div class="toolbar-group">
          <label class="toolbar-field">
            <span>模型</span>
            <select v-model="chat.options.model" :disabled="chat.streaming.value">
              <option v-for="model in models" :key="model.id" :value="model.id" :disabled="!model.available">
                {{ model.label }}{{ model.available ? '' : '（未配置）' }}
              </option>
            </select>
          </label>
          <label class="toolbar-field temp-field">
            <span>温度 <b>{{ Number(chat.options.temperature).toFixed(1) }}</b></span>
            <input
              v-model.number="chat.options.temperature"
              type="range"
              min="0"
              max="1.5"
              step="0.1"
              :disabled="chat.streaming.value"
              aria-label="模型温度"
            />
          </label>
          <details class="temp-help">
            <summary>温度分析</summary>
            <div class="temp-pop">
              <strong>当前：{{ temperatureLabel }}</strong>
              <p>温度越低越稳定、越适合制度条款；越高越发散，不适合金额/时限/权限类问答。</p>
              <ul>
                <li v-for="item in temperatureGuidance" :key="item.range">
                  <b>{{ item.range }}</b> {{ item.label }} · {{ item.use }}
                </li>
              </ul>
            </div>
          </details>
        </div>
        <div class="toolbar-group context-group">
          <label class="toolbar-field">
            <span>身份</span>
            <select v-model="chat.options.role" :disabled="chat.streaming.value">
              <option v-for="role in roles" :key="role" :value="role">{{ role }}</option>
            </select>
          </label>
          <label class="toolbar-field">
            <span>校区</span>
            <select v-model="chat.options.campus" :disabled="chat.streaming.value">
              <option v-for="item in campuses" :key="item" :value="item">{{ item }}</option>
              <option value="">未指定</option>
            </select>
          </label>
          <label class="toolbar-field">
            <span>受众</span>
            <select v-model="chat.options.audience" :disabled="chat.streaming.value">
              <option v-for="item in audiences" :key="item" :value="item">{{ item }}</option>
              <option value="">未指定</option>
            </select>
          </label>
        </div>
      </div>

      <div ref="scroller" class="messages" @scroll="onScroll">
        <div v-if="chat.loadingSession.value" class="empty-state">
          <span class="spinner" aria-hidden="true"></span>
          <div>正在读取对话…</div>
        </div>

        <template v-else>
          <div v-if="!messages.length" class="hero">
            <div class="hero-badge">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z" fill="currentColor"/>
              </svg>
              西藏大学 · 依据可追溯
            </div>
            <h1>校园事务，<em>有据可查</em></h1>
            <p>
              我是{{ meta?.brand || '西藏大学校园问答' }}。回答前会先检索现行制度，再按
              <b>生效版本、角色权限、校区/受众</b>过滤；依据不足、版本冲突或越权内容会明确说明，不替学校“猜答案”。
            </p>
            <div class="capabilities">
              <span><Check /> 版本与时效</span>
              <span><Check /> 角色权限</span>
              <span><Check /> 冲突识别</span>
              <span><Check /> LangGraph 轨迹</span>
            </div>
            <div class="suggestions">
              <button
                v-for="question in suggestions"
                :key="question.question"
                class="suggestion"
                type="button"
                @click="$emit('ask', question.question)"
              >
                <span class="s-intent">{{ intentLabel(question.intent) }}</span>
                {{ question.question }}
              </button>
            </div>
            <p class="demo-notice">{{ meta?.notice }}</p>
          </div>

          <MessageItem
            v-for="(message, index) in messages"
            :key="message.id || `local-${index}`"
            :message="message"
            :meta="meta"
            @ask="$emit('ask', $event)"
            @open-citation="$emit('open-citation', $event)"
            @feedback="onFeedback"
          />
        </template>
      </div>

      <Composer
        :busy="chat.streaming.value"
        :placeholder="placeholder"
        @send="onSend"
        @stop="chat.stop()"
      />
    </section>

    <aside class="citation-rail" aria-label="回答依据">
      <div class="rail-card">
        <div class="rail-head">
          <h3>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M5 4h10l4 4v12H5V4Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>
              <path d="M9 11h6M9 14.5h4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
            </svg>
            本轮依据
          </h3>
          <p v-if="lastAssistant">
            意图：{{ lastAssistant.intent?.label || '识别中' }}
            <span v-if="lastAssistant.answer_state_label"> · {{ lastAssistant.answer_state_label }}</span>
            · {{ citationCount }} 条依据
          </p>
          <p v-else>回答中会展示实际引用的制度条款</p>
        </div>
        <div class="rail-body">
          <template v-if="lastCitations.length">
            <button
              v-for="citation in lastCitations"
              :key="`${citation.chunk_id || citation.chunk_key}-${citation.marker}`"
              class="citation-item"
              type="button"
              @click="$emit('open-citation', citation)"
            >
              <span class="citation-marker">{{ citation.marker }}</span>
              <span class="citation-info">
                <span class="citation-title">{{ citation.title }}</span>
                <span class="citation-sub">
                  {{ citation.article || citation.heading || citation.category || '校园资料' }}
                  <template v-if="citation.version"> · {{ citation.version }}</template>
                </span>
                <span v-if="citation.status" class="citation-sub">{{ citation.status }}</span>
              </span>
            </button>
          </template>
          <div v-else class="rail-empty">
            提问后，这里会列出回答实际引用的制度条款；点击可查看原文、版本、生效时间与官网链接。
          </div>
        </div>
        <div v-if="lastAssistant" class="rail-note">
          <strong>结构化结果</strong><br />
          {{ stateLabel(lastAssistant.answer_state) }}
          · 置信度 {{ lastAssistant.confidence != null ? `${Math.round(lastAssistant.confidence * 100)}%` : '—' }}
          <span v-if="lastAssistant.latency_ms"> · {{ lastAssistant.latency_ms }} ms</span>
          <span v-if="lastAssistant.needs_human"> · 建议核实</span>
          <div v-if="lastAssistant.model" class="rail-model">
            {{ lastAssistant.model }} · 温度 {{ Number(lastAssistant.temperature ?? 0).toFixed(1) }}
          </div>
          <details v-if="lastAssistant.trace?.length" class="trace">
            <summary>LangGraph 执行轨迹</summary>
            <div>{{ lastAssistant.trace.join(' → ') }}</div>
          </details>
        </div>
      </div>
    </aside>
  </div>
</template>

<script setup>
import { computed, h, nextTick, ref, watch } from 'vue'
import MessageItem from './MessageItem.vue'
import Composer from './Composer.vue'

const Check = () => h('svg', { width: 13, height: 13, viewBox: '0 0 24 24', fill: 'none' }, [
  h('path', {
    d: 'M5 12.5l4 4L19 7',
    stroke: 'currentColor',
    'stroke-width': 2,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
  }),
])

const props = defineProps({
  chat: { type: Object, required: true },
  meta: { type: Object, default: null },
})
defineEmits(['ask', 'open-citation'])

const scroller = ref(null)
const stickToBottom = ref(true)

const messages = computed(() => props.chat.messages.value)
const suggestions = computed(() => props.meta?.suggested_questions || [])
const models = computed(() => (props.meta?.models || []).filter((item) => item.available || item.id === props.meta?.default_model))
const roles = computed(() => props.meta?.roles || ['师生用户', '部门编辑', '业务审核人', '平台管理员'])
const campuses = computed(() => props.meta?.campuses || ['新校区', '老校区', '全校'])
const audiences = computed(() => props.meta?.audiences || ['本科生', '研究生', '教职工', '全体'])
const temperatureGuidance = computed(() => props.meta?.temperature?.guidance || [])
const temperatureLabel = computed(() => {
  const value = Number(props.chat.options.temperature)
  const item = [...temperatureGuidance.value].reverse().find((entry) => {
    const low = Number(String(entry.range).split('–')[0])
    return value >= low
  })
  return item ? `${item.label}（${item.range}）` : '平衡'
})

const lastAssistant = computed(() => {
  for (let index = messages.value.length - 1; index >= 0; index -= 1) {
    if (messages.value[index].role === 'assistant') return messages.value[index]
  }
  return null
})
const lastCitations = computed(() => lastAssistant.value?.citations || [])
const citationCount = computed(() => lastCitations.value.length)
const placeholder = computed(() =>
  messages.value.length
    ? '继续追问，比如“那超过7天呢？”'
    : '例如：新校区2026级本科新生报到要带哪些材料？',
)

function intentLabel(intent) {
  const map = {
    registration: '迎新报到',
    leave: '请假考勤',
    status: '学籍管理',
    scholarship: '奖助评优',
    library: '图书馆',
    card: '一卡通',
    logistics: '后勤服务',
    policy: '制度与版本',
    small_talk: '问候',
    feedback: '反馈',
    other: '其他',
  }
  return map[intent] || '校园咨询'
}

function stateLabel(state) {
  const map = {
    sufficient: '依据充分',
    condition_missing: '条件不足',
    conflict: '依据冲突',
    no_evidence: '未检索到依据',
  }
  return map[state] || '依据状态未知'
}

function onScroll() {
  const element = scroller.value
  if (!element) return
  stickToBottom.value = element.scrollHeight - element.scrollTop - element.clientHeight < 130
}

function scrollToBottom() {
  const element = scroller.value
  if (!element) return
  element.scrollTop = element.scrollHeight
}

watch(
  () => [
    messages.value.length,
    lastAssistant.value?.content?.length || 0,
    lastAssistant.value?.streaming || false,
  ],
  async () => {
    await nextTick()
    if (!messages.value.length) {
      // New chat: always show the hero from the top instead of preserving the
      // previous conversation's scroll position.
      stickToBottom.value = true
      if (scroller.value) scroller.value.scrollTop = 0
      return
    }
    if (!stickToBottom.value) return
    scrollToBottom()
  },
  { flush: 'post' },
)

function onSend(text) {
  stickToBottom.value = true
  props.chat.send(text)
}

function onFeedback(payload) {
  props.chat.submitFeedback(payload.messageId, payload.rating, payload.comment)
}
</script>
