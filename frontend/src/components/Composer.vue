<template>
  <div class="composer">
    <div class="composer-box">
      <textarea
        ref="textarea"
        v-model="draft"
        class="composer-textarea"
        :placeholder="placeholder"
        maxlength="4000"
        rows="1"
        aria-label="输入校园制度问题"
        @input="resize"
        @keydown="onKeydown"
      ></textarea>
      <div class="composer-actions">
        <span class="composer-hint">Enter 发送 · Shift + Enter 换行 · 回答会标注知识库依据</span>
        <span class="char-count">{{ draft.length }}/4000</span>
        <button v-if="busy" class="stop-btn" type="button" @click="$emit('stop')">停止生成</button>
        <button v-else class="send-btn" type="button" :disabled="!draft.trim()" @click="submit">
          发送
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M4 12 20 4l-5 8 5 8-16-8Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>
          </svg>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'

const props = defineProps({
  busy: { type: Boolean, default: false },
  placeholder: { type: String, default: '输入你的校园事务问题…' },
})
const emit = defineEmits(['send', 'stop'])
const draft = ref('')
const textarea = ref(null)

function resize() {
  const element = textarea.value
  if (!element) return
  element.style.height = 'auto'
  element.style.height = `${Math.min(180, element.scrollHeight)}px`
}

function submit() {
  const value = draft.value.trim()
  if (!value || props.busy) return
  emit('send', value)
  draft.value = ''
  requestAnimationFrame(resize)
}

function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}
</script>
