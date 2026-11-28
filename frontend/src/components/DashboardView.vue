<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>数据看板</h1>
        <p>从 MySQL 实时聚合会话、意图、反馈与延迟；数据用于持续优化知识库和回答质量。</p>
      </div>
      <div class="page-actions">
        <span v-if="updatedAt" class="pill">更新于 {{ updatedAt }}</span>
        <button class="btn" type="button" :disabled="loading" @click="load">刷新</button>
      </div>
    </div>

    <div v-if="error" class="empty-state" style="color: var(--danger)">{{ error }}</div>
    <div v-else-if="!metrics" class="empty-state"><span class="spinner"></span> 正在聚合数据…</div>

    <template v-else>
      <div class="metric-grid">
        <div class="metric-card">
          <div class="metric-label">累计会话</div>
          <div class="metric-value">{{ metrics.totals.sessions }}</div>
          <div class="metric-foot">{{ metrics.totals.messages }} 条消息</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">知识版本</div>
          <div class="metric-value">{{ metrics.totals.documents }}</div>
          <div class="metric-foot">{{ metrics.totals.chunks }} 个检索切片</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">满意度</div>
          <div class="metric-value">{{ Math.round(metrics.satisfaction.rate * 100) }}%</div>
          <div class="metric-foot">{{ metrics.satisfaction.positive }} 赞 / {{ metrics.satisfaction.negative }} 踩</div>
        </div>
        <div class="metric-card">
          <div class="metric-label">平均响应</div>
          <div class="metric-value">{{ metrics.latency.avg_ms }}<span style="font-size: 13px; color: var(--muted)"> ms</span></div>
          <div class="metric-foot">P95 {{ metrics.latency.p95_ms }} ms</div>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom: 16px">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>意图分布</h2>
              <p>用户问题被识别到的业务意图</p>
            </div>
            <span class="pill" style="margin-left: auto">{{ metrics.needs_human }} 条建议核实</span>
          </div>
          <div class="panel-body">
            <div v-if="!metrics.intents.length" class="empty-state">还没有意图记录。</div>
            <div v-else class="bar-list">
              <div v-for="intent in metrics.intents" :key="intent.intent" class="bar-row">
                <span class="name">{{ intent.label }}</span>
                <span class="bar-track"><span class="bar-fill" :style="{ width: `${Math.max(3, intent.share * 100)}%` }"></span></span>
                <span class="value">{{ intent.count }}</span>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>近 7 天会话</h2>
              <p>按会话创建时间统计</p>
            </div>
          </div>
          <div class="panel-body">
            <div class="chart">
              <div v-for="day in metrics.daily" :key="day.date" class="chart-col">
                <span class="chart-label">{{ day.sessions }}</span>
                <span class="chart-bar" :style="{ height: `${barHeight(day.sessions)}%` }"></span>
                <span class="chart-label">{{ day.date.slice(5) }}</span>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div class="grid-2" style="margin-bottom: 16px">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>回答依据状态</h2>
              <p>依据充分 / 条件不足 / 依据冲突 / 未检索到依据</p>
            </div>
          </div>
          <div class="panel-body">
            <div v-if="!metrics.answer_states?.length" class="empty-state">还没有问答记录。</div>
            <div v-else class="bar-list">
              <div v-for="state in metrics.answer_states" :key="state.state" class="bar-row">
                <span class="name">{{ state.label }}</span>
                <span class="bar-track"><span class="bar-fill" :style="{ width: `${Math.max(3, state.share * 100)}%` }"></span></span>
                <span class="value">{{ state.count }}</span>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>模型使用</h2>
              <p>不同模型的实际调用量与平均延迟</p>
            </div>
          </div>
          <div class="panel-body">
            <div v-if="!metrics.models?.length" class="empty-state">还没有模型调用记录。</div>
            <div v-else class="bar-list">
              <div v-for="model in metrics.models" :key="model.model" class="bar-row">
                <span class="name">{{ model.model }}</span>
                <span class="bar-track"><span class="bar-fill" :style="{ width: `${modelShare(model.count)}%` }"></span></span>
                <span class="value">{{ model.count }} · {{ model.avg_latency_ms }}ms</span>
              </div>
            </div>
            <div v-if="metrics.temperatures?.length" class="temperature-table">
              <div class="temperature-head"><span>温度区间</span><span>次数</span><span>平均延迟</span></div>
              <div v-for="item in metrics.temperatures" :key="item.label" class="temperature-row">
                <span>{{ item.label }}</span>
                <span>{{ item.count }}</span>
                <span>{{ item.avg_latency_ms }} ms</span>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div class="grid-2">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>待核实问题</h2>
              <p>条件不足、依据冲突、无可靠依据，或模型判为需要人工确认</p>
            </div>
          </div>
          <div class="panel-body">
            <div v-if="!metrics.recent_needs_human.length" class="empty-state">
              <strong>暂无待核实问题</strong>
              当前回答依据充分，或没有出现条件不足/冲突/无依据。
            </div>
            <div v-else class="needs-list">
              <div v-for="item in metrics.recent_needs_human" :key="item.message_id" class="needs-item">
                <span class="dot"></span>
                <div class="text">
                  <strong>{{ item.title || '未命名会话' }} · {{ item.intent_label || item.intent }}</strong>
                  {{ item.content }}
                  <span class="tag" style="margin-left: 4px">{{ item.session_id }}</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>最近反馈</h2>
              <p>来自聊天回答下方的赞踩与补充意见</p>
            </div>
          </div>
          <div class="panel-body">
            <div v-if="!metrics.recent_feedback.length" class="empty-state">还没有用户反馈。</div>
            <div v-else class="feedback-list">
              <div v-for="item in metrics.recent_feedback" :key="item.id" class="feedback-item">
                <div class="head">
                  <span :class="item.rating > 0 ? 'tag brand' : 'tag danger'">{{ item.rating > 0 ? '有帮助' : '需改进' }}</span>
                  <span>{{ item.session_id }}</span>
                  <span v-if="item.reason">· {{ item.reason }}</span>
                </div>
                <p>{{ item.comment || item.message }}</p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { apiRequest } from '../api'

const emit = defineEmits(['toast'])
const metrics = ref(null)
const loading = ref(false)
const error = ref('')
const updatedAt = ref('')
let timer = null

function formatTime() {
  return new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    metrics.value = await apiRequest('/api/admin/metrics')
    updatedAt.value = formatTime()
  } catch (failure) {
    error.value = failure.message
    emit('toast', failure.message)
  } finally {
    loading.value = false
  }
}

function barHeight(value) {
  const max = Math.max(1, ...(metrics.value?.daily || []).map((item) => item.sessions))
  return Math.max(6, Math.round((value / max) * 100))
}

function modelShare(count) {
  const max = Math.max(1, ...(metrics.value?.models || []).map((item) => item.count))
  return Math.max(4, Math.round((count / max) * 100))
}

onMounted(() => {
  void load()
  timer = window.setInterval(load, 30000)
})
onUnmounted(() => window.clearInterval(timer))
</script>
