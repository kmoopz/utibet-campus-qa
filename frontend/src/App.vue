<template>
  <div class="app-shell">
    <aside class="sidebar" :class="{ open: mobileOpen }">
      <div class="brand">
        <div class="brand-mark">
          <svg width="21" height="21" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M4 15.5c0-3.4 3.6-5.6 8.2-5.6 4.7 0 8.3 2.2 8.3 5.6 0 3.2-3.6 5.3-8.3 5.3-4.6 0-8.2-2.1-8.2-5.3Z" fill="currentColor" opacity=".92"/>
            <path d="m20.2 14 2.3-1.6v6.2l-2.3-1.6Z" fill="currentColor" opacity=".65"/>
            <circle cx="9.2" cy="15.1" r="1" fill="#0b2f2c"/>
            <path d="M12 6.4c0-1.5 1.1-2.6 2.5-2.6" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>
            <circle cx="16.8" cy="9.8" r=".8" fill="currentColor" opacity=".65"/>
          </svg>
        </div>
        <div class="brand-text">
          <div class="brand-name">{{ meta?.brand || '西藏大学校园问答' }}</div>
          <div class="brand-sub">可信制度问答 · 依据可追溯</div>
        </div>
      </div>

      <button class="new-chat-btn" type="button" @click="startNewChat">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
        </svg>
        开始新对话
      </button>

      <nav class="nav" aria-label="主导航">
        <button
          v-for="item in navItems"
          :key="item.key"
          class="nav-item"
          :class="{ active: view === item.key }"
          type="button"
          @click="navigate(item.key)"
        >
          <component :is="item.icon" />
          <span>{{ item.label }}</span>
          <span v-if="item.key === 'knowledge' && meta" class="nav-badge">{{ meta.intents.length }} 意图</span>
        </button>
      </nav>

      <div class="sidebar-section-title">
        <span>最近对话</span>
        <span v-if="chat.sessions.value.length">{{ chat.sessions.value.length }}</span>
      </div>
      <div class="sessions">
        <div v-if="!chat.sessions.value.length" class="sidebar-empty">
          还没有对话。问一句“请假超过3天找谁审批？”开始吧。
        </div>
        <div
          v-for="session in chat.sessions.value"
          :key="session.public_id"
          class="session-item"
          :class="{ active: chat.activeSessionId.value === session.public_id }"
          role="button"
          tabindex="0"
          @click="openSession(session.public_id)"
          @keydown.enter="openSession(session.public_id)"
        >
          <span class="session-title">{{ session.title || '新对话' }}</span>
          <span class="session-time">{{ relativeTime(session.updated_at) }}</span>
          <button
            class="session-delete"
            type="button"
            :aria-label="`删除对话 ${session.title}`"
            @click.stop="removeSession(session.public_id)"
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M4 7h16M9 7V5h6v2m-8 0 1 13h8l1-13" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </button>
        </div>
      </div>

      <div class="sidebar-footer">
        <div class="sidebar-status">
          <span class="status-dot" :class="{ online: meta }"></span>
          <span v-if="meta">{{ meta.llm_mode === 'mock' ? '演示模式 · 检索模板' : `${selectedModelLabel} · 在线` }}</span>
          <span v-else>正在连接后端…</span>
        </div>
        <div class="sidebar-links">
          <a :href="apiDocsUrl" target="_blank" rel="noreferrer">API 文档</a>
          <a href="#/about" @click.prevent="navigate('about')">系统说明</a>
        </div>
      </div>
    </aside>

    <div v-if="mobileOpen" class="sidebar-backdrop" @click="mobileOpen = false"></div>

    <div class="main">
      <header class="topbar">
        <button class="icon-btn mobile-menu" type="button" aria-label="打开菜单" @click="mobileOpen = true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
          </svg>
        </button>
        <div>
          <div class="topbar-title">{{ pageTitle }}</div>
          <div class="topbar-sub">{{ pageSub }}</div>
        </div>
        <div class="topbar-actions">
          <span class="pill">
            <span class="dot" :class="meta ? (meta.llm_mode === 'mock' ? 'mock' : 'on') : ''"></span>
            {{ meta ? (meta.llm_mode === 'mock' ? '演示模式' : selectedModelLabel) : '连接中' }}
          </span>
          <a class="icon-btn" :href="apiDocsUrl" target="_blank" rel="noreferrer" title="打开 API 文档" aria-label="API 文档">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M7 3h7l4 4v14H7V3Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>
              <path d="M14 3v4h4M9.5 12h5M9.5 15.5h5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
            </svg>
          </a>
          <button class="icon-btn" type="button" :aria-label="dark ? '切换到浅色模式' : '切换到深色模式'" @click="toggleTheme">
            <svg v-if="dark" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="1.7"/>
              <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
            </svg>
            <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>
            </svg>
          </button>
        </div>
      </header>

      <main class="content" :class="{ 'no-scroll': view === 'chat' }">
        <ChatView
          v-if="view === 'chat'"
          :chat="chat"
          :meta="meta"
          @ask="ask"
          @open-citation="openCitation"
        />
        <KnowledgeView v-else-if="view === 'knowledge'" :meta="meta" @toast="showToast" />
        <DashboardView v-else-if="view === 'dashboard'" @toast="showToast" />
        <AboutView v-else :meta="meta" />
      </main>
    </div>

    <CitationDrawer v-if="citation" :citation="citation" @close="citation = null" />

    <div v-if="toast" class="toast" role="status">
      <span>{{ toast }}</span>
      <button type="button" aria-label="关闭提示" @click="toast = ''">×</button>
    </div>
  </div>
</template>

<script setup>
import { computed, h, onMounted, ref, watch } from 'vue'
import { apiRequest } from './api'
import { useChat } from './composables/useChat'
import ChatView from './components/ChatView.vue'
import KnowledgeView from './components/KnowledgeView.vue'
import DashboardView from './components/DashboardView.vue'
import AboutView from './components/AboutView.vue'
import CitationDrawer from './components/CitationDrawer.vue'

const chat = useChat()
const meta = ref(null)
const view = ref(readView())
const mobileOpen = ref(false)
const dark = ref(document.documentElement.dataset.theme === 'dark')
const toast = ref('')
const citation = ref(null)
let toastTimer = null

function readView() {
  const hash = window.location.hash.replace(/^#\/?/, '')
  return ['chat', 'knowledge', 'dashboard', 'about'].includes(hash) ? hash : 'chat'
}

const IconChat = () => h('svg', { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none' }, [
  h('path', { d: 'M4 5.5h16v11H9l-5 4v-15Z', stroke: 'currentColor', 'stroke-width': 1.7, 'stroke-linejoin': 'round' }),
])
const IconBook = () => h('svg', { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none' }, [
  h('path', { d: 'M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Z', stroke: 'currentColor', 'stroke-width': 1.7, 'stroke-linejoin': 'round' }),
  h('path', { d: 'M8 7h8M8 11h6', stroke: 'currentColor', 'stroke-width': 1.7, 'stroke-linecap': 'round' }),
])
const IconChart = () => h('svg', { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none' }, [
  h('path', { d: 'M4 20V10m5 10V4m5 16v-7m5 7V8', stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round' }),
])
const IconInfo = () => h('svg', { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none' }, [
  h('circle', { cx: 12, cy: 12, r: 9, stroke: 'currentColor', 'stroke-width': 1.7 }),
  h('path', { d: 'M12 11v5M12 8h.01', stroke: 'currentColor', 'stroke-width': 1.9, 'stroke-linecap': 'round' }),
])

const navItems = [
  { key: 'chat', label: '校园问答', icon: IconChat },
  { key: 'knowledge', label: '知识库', icon: IconBook },
  { key: 'dashboard', label: '数据看板', icon: IconChart },
  { key: 'about', label: '系统说明', icon: IconInfo },
]

const titles = {
  chat: ['西藏大学校园智能问答', '多轮对话 · 版本/权限过滤 · LangGraph 引用溯源'],
  knowledge: ['校园制度知识库', '版本、状态、角色与校区范围的可审计投影'],
  dashboard: ['运营数据看板', '依据状态、模型与温度、满意度与待核实问题'],
  about: ['系统说明', '架构、数据治理、LangGraph 与提示词工程'],
}
const pageTitle = computed(() => titles[view.value][0])
const pageSub = computed(() => titles[view.value][1])
const selectedModelLabel = computed(() => {
  const model = (meta.value?.models || []).find((item) => item.id === chat.options.model)
  return model?.label || meta.value?.model || '模型'
})
const apiDocsUrl = '/docs'

function navigate(next) {
  view.value = next
  window.location.hash = `#/${next}`
  mobileOpen.value = false
}

function ask(text) {
  if (view.value !== 'chat') navigate('chat')
  void chat.send(text)
}

function startNewChat() {
  chat.newChat()
  if (view.value !== 'chat') navigate('chat')
  mobileOpen.value = false
}

async function openSession(sessionId) {
  await chat.selectSession(sessionId)
  if (view.value !== 'chat') navigate('chat')
  mobileOpen.value = false
}

async function removeSession(sessionId) {
  if (!window.confirm('确定删除这段对话吗？删除后不可恢复。')) return
  await chat.deleteSession(sessionId)
  showToast('对话已删除')
}

function openCitation(citationData) {
  citation.value = citationData
}

function showToast(message) {
  toast.value = message
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value = ''
  }, 5200)
}

function relativeTime(value) {
  if (!value) return ''
  const text = typeof value === 'string' && !/[zZ]|[+-]\d{2}:?\d{2}$/.test(value) ? `${value}Z` : value
  const date = new Date(text)
  const delta = Math.max(0, Date.now() - date.getTime())
  const minutes = Math.floor(delta / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days} 天前`
  return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
}

function toggleTheme() {
  dark.value = !dark.value
  const next = dark.value ? 'dark' : 'light'
  document.documentElement.dataset.theme = next
  try {
    localStorage.setItem('smartqa-theme', next)
  } catch (error) {
    // Theme is a convenience; storage can be unavailable.
  }
}

watch(
  () => chat.error.value,
  (message) => {
    if (message) showToast(message)
  },
)

onMounted(async () => {
  try {
    meta.value = await apiRequest('/api/meta')
    chat.setMeta(meta.value)
  } catch (failure) {
    showToast(failure.message)
  }
  await chat.loadSessions()
  const askParam = new URLSearchParams(window.location.search).get('ask')
  if (askParam && askParam.trim()) {
    chat.newChat()
    void chat.send(askParam.trim())
    return
  }
  const initial = chat.sessions.value[0]
  if (initial && !chat.activeSessionId.value) {
    await chat.selectSession(initial.public_id)
  }
})

window.addEventListener('hashchange', () => {
  view.value = readView()
  mobileOpen.value = false
})
</script>
