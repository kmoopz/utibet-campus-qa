<template>
  <div class="drawer-backdrop" @click.self="$emit('close')">
    <aside class="drawer" role="dialog" aria-modal="true" aria-label="知识来源详情">
      <div class="drawer-head">
        <div>
          <h3>{{ detail?.document_title || citation.title || '知识来源' }}</h3>
          <p>{{ detail?.heading || citation.heading || citation.article || citation.category || '校园制度资料' }}</p>
        </div>
        <button class="drawer-close" type="button" aria-label="关闭" @click="$emit('close')">×</button>
      </div>
      <div class="drawer-body">
        <div class="drawer-meta">
          <span v-if="detail?.category || citation.category" class="tag brand">{{ detail?.category || citation.category }}</span>
          <span v-if="detail?.source_type || citation.source_type" class="tag">{{ detail?.source_type || citation.source_type }}</span>
          <span v-if="detail?.version || citation.version" class="tag">版本 {{ detail?.version || citation.version }}</span>
          <span v-if="detail?.status || citation.status" class="tag">{{ detail?.status || citation.status }}</span>
          <span v-if="citation.article" class="tag">{{ citation.article }}</span>
          <span v-if="citation.marker" class="tag">引用 [{{ citation.marker }}]</span>
        </div>
        <div v-if="citation.doc_no || citation.dept" class="drawer-meta">
          <span v-if="citation.doc_no" class="tag">{{ citation.doc_no }}</span>
          <span v-if="citation.dept" class="tag">{{ citation.dept }}</span>
          <span v-if="citation.effective_from" class="tag">
            生效 {{ citation.effective_from }}<template v-if="citation.effective_to"> 至 {{ citation.effective_to }}</template>
          </span>
        </div>

        <div v-if="loading" class="empty-state">
          <span class="spinner" aria-hidden="true"></span>
          <div>正在读取原文…</div>
        </div>
        <div v-else-if="error" class="empty-state">
          <strong>原文读取失败</strong>
          {{ error }}
        </div>
        <div v-else class="drawer-text">{{ detail?.content || citation.snippet || '这条引用没有可显示的原文。' }}</div>

        <div v-if="citation.scope_campus?.length || citation.scope_audience?.length" class="drawer-scope">
          <span v-if="citation.scope_campus?.length">校区：{{ citation.scope_campus.join('、') }}</span>
          <span v-if="citation.scope_audience?.length">受众：{{ citation.scope_audience.join('、') }}</span>
        </div>

        <div v-if="detail?.source_url || citation.source_url" style="margin-top: 18px">
          <a :href="detail?.source_url || citation.source_url" target="_blank" rel="noreferrer" class="btn sm">打开原始来源 ↗</a>
        </div>
        <p class="hint" style="margin-top: 16px; font-size: 11px; color: var(--muted-2); line-height: 1.6">
          该片段来自校园制度知识库。回答只应引用当前有效、且对当前角色/校区可见的条款；
          若原文与回答不一致，请以学校官方文件为准。
        </p>
      </div>
    </aside>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { apiRequest } from '../api'

const props = defineProps({
  citation: { type: Object, required: true },
})
const emit = defineEmits(['close'])

const detail = ref(null)
const loading = ref(false)
const error = ref('')

async function load() {
  if (!props.citation?.chunk_id) return
  loading.value = true
  try {
    detail.value = await apiRequest(`/api/knowledge/chunks/${props.citation.chunk_id}`)
  } catch (failure) {
    error.value = failure.message
  } finally {
    loading.value = false
  }
}

function onKeydown(event) {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  void load()
})
onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
})
</script>
