<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>校园制度知识库</h1>
        <p>
          文件目录是唯一事实源；MySQL 只保存可审计的投影。每个版本都带状态、生效期、校区/受众与角色范围，
          检索时先过滤再匹配。
        </p>
      </div>
      <div class="page-actions">
        <input
          v-if="meta && !meta.admin_enabled"
          v-model="adminToken"
          class="input"
          style="max-width: 180px"
          type="password"
          placeholder="x-admin-token"
          aria-label="索引管理令牌"
          @change="rememberAdminToken"
        />
        <button class="btn" type="button" :disabled="busy" @click="reload">刷新</button>
        <button class="btn" type="button" :disabled="busy" @click="reindex">重建 MySQL 投影</button>
      </div>
    </div>

    <div class="stats-row">
      <div class="stat-card">
        <div class="label">制度/问答版本</div>
        <div class="value">{{ documents.length }}</div>
        <div class="sub">含失效、草稿与受限版本</div>
      </div>
      <div class="stat-card">
        <div class="label">可检索切片</div>
        <div class="value">{{ totalChunks }}</div>
        <div class="sub">按条款/答案切片</div>
      </div>
      <div class="stat-card">
        <div class="label">业务分类</div>
        <div class="value">{{ categories.length }}</div>
        <div class="sub">{{ categories.join(' · ') || '暂无' }}</div>
      </div>
      <div class="stat-card">
        <div class="label">检索与治理</div>
        <div class="value" style="font-size: 18px">BM25 + 硬过滤</div>
        <div class="sub">状态/时效/角色/校区/受众</div>
      </div>
    </div>

    <div class="grid-2 knowledge-grid">
      <section class="panel">
        <div class="panel-head">
          <div>
            <h2>版本清单</h2>
            <p>展示全部版本，便于核对“为什么旧版没有被引用”</p>
          </div>
          <div class="page-actions" style="margin-left: auto">
            <input v-model="query" class="input" style="max-width: 170px" placeholder="标题 / 分类 / 文号" @keyup.enter="reload" />
            <select v-model="statusFilter" class="input" style="max-width: 130px">
              <option value="">全部状态</option>
              <option value="已发布">已发布</option>
              <option value="已失效">已失效</option>
              <option value="草稿">草稿</option>
              <option value="已下线">已下线</option>
            </select>
          </div>
        </div>
        <div class="panel-body">
          <div v-if="loading" class="empty-state"><span class="spinner"></span> 载入知识库…</div>
          <div v-else-if="!filteredDocuments.length" class="empty-state">
            <strong>没有符合筛选条件的版本</strong>
            清空筛选条件后重试。
          </div>
          <div v-else class="doc-list">
            <article v-for="document in filteredDocuments" :key="document.public_id" class="doc-card">
              <div class="doc-card-top">
                <div style="min-width: 0">
                  <h3>{{ document.title }}</h3>
                  <p>
                    {{ document.dept || '未知部门' }}
                    <template v-if="document.doc_no"> · {{ document.doc_no }}</template>
                    <template v-if="document.description"> · {{ document.description }}</template>
                  </p>
                </div>
                <div class="doc-card-actions">
                  <span class="status-tag" :class="statusClass(document.status)">{{ document.status }}</span>
                  <button class="btn sm" type="button" @click="testDocument(document)">检索</button>
                </div>
              </div>
              <div class="doc-meta">
                <span class="tag brand">{{ document.category }}</span>
                <span class="tag">{{ document.version }}</span>
                <span>{{ document.chunk_count }} 个切片</span>
                <span>{{ document.source_type === 'faq' ? '日常问答' : '制度文件' }}</span>
                <span v-if="document.effective_from">生效 {{ document.effective_from }}</span>
                <span v-if="document.scope_campus?.length">校区 {{ document.scope_campus.join('、') }}</span>
                <span v-if="document.scope_audience?.length">受众 {{ document.scope_audience.join('、') }}</span>
                <span v-if="document.allowed_roles?.length">可见角色 {{ document.allowed_roles.join('、') }}</span>
                <a v-if="document.source_url" :href="document.source_url" target="_blank" rel="noreferrer">原文 ↗</a>
              </div>
            </article>
          </div>
        </div>
      </section>

      <div style="display: flex; flex-direction: column; gap: 16px">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>检索测试</h2>
              <p>用当前身份/校区/受众模拟一次可见性过滤与 BM25 召回</p>
            </div>
          </div>
          <div class="panel-body">
            <div class="form-grid">
              <div class="field">
                <label for="search-role">身份</label>
                <select id="search-role" v-model="searchRole" class="input">
                  <option v-for="role in meta?.roles || []" :key="role" :value="role">{{ role }}</option>
                </select>
              </div>
              <div class="field">
                <label for="search-campus">校区</label>
                <select id="search-campus" v-model="searchCampus" class="input">
                  <option v-for="item in meta?.campuses || []" :key="item" :value="item">{{ item }}</option>
                  <option value="">未指定</option>
                </select>
              </div>
              <div class="field">
                <label for="search-audience">受众</label>
                <select id="search-audience" v-model="searchAudience" class="input">
                  <option v-for="item in meta?.audiences || []" :key="item" :value="item">{{ item }}</option>
                  <option value="">未指定</option>
                </select>
              </div>
            </div>
            <div class="toolbar" style="margin-bottom: 8px">
              <input v-model="searchQuery" class="input" style="max-width: none; flex: 1" placeholder="例如：新校区宿舍可以自己装路由器吗？" @keyup.enter="runSearch" />
              <button class="btn primary sm" type="button" :disabled="searching || !searchQuery.trim()" @click="runSearch">检索</button>
            </div>
            <div v-if="searching" class="empty-state"><span class="spinner"></span> 正在召回…</div>
            <div v-else-if="!hits.length" class="empty-state" style="padding: 20px 8px">
              输入问题后查看排序结果；结果只会来自当前身份有权访问、且现行有效的版本。
            </div>
            <div v-else>
              <div v-for="hit in hits" :key="hit.chunk_id || hit.chunk_key" class="search-result" style="cursor: pointer" @click="openHit(hit)">
                <div class="meta">
                  <span>{{ hit.document_title }} · {{ hit.article || hit.heading || '正文' }}</span>
                  <span class="score">{{ Math.round(hit.score * 100) }}%</span>
                </div>
                <div class="snippet">{{ hit.snippet }}</div>
                <div class="doc-meta" style="margin-top: 8px">
                  <span class="tag">{{ hit.version }}</span>
                  <span class="tag">{{ hit.status }}</span>
                  <span v-if="hit.dept">{{ hit.dept }}</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2>数据治理说明</h2>
              <p>为什么需要“版本 + 状态 + 权限”</p>
            </div>
          </div>
          <div class="panel-body">
            <ul class="governance-list">
              <li><b>草稿/已失效/已下线不参与问答</b>，只保留在管理视图中供审计。</li>
              <li><b>角色硬过滤</b>：师生用户无法检索校内限定台账；部门编辑/审核人可见。</li>
              <li><b>校区/受众过滤</b>：新校区文件不会被用来回答老校区问题；条件不足会先追问。</li>
              <li><b>冲突不替用户选择</b>：同一主题的多条现行资料结论相反时，返回冲突提示并列出双方来源。</li>
            </ul>
            <p class="demo-notice">{{ meta?.notice }}</p>
          </div>
        </section>
      </div>
    </div>

    <CitationDrawer v-if="drawerCitation" :citation="drawerCitation" @close="drawerCitation = null" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { adminHeaders, apiRequest } from '../api'
import CitationDrawer from './CitationDrawer.vue'

const props = defineProps({ meta: { type: Object, default: null } })
const emit = defineEmits(['toast'])

const documents = ref([])
const loading = ref(false)
const busy = ref(false)
const searching = ref(false)
const query = ref('')
const statusFilter = ref('')
const searchQuery = ref('')
const searchRole = ref('师生用户')
const searchCampus = ref('新校区')
const searchAudience = ref('本科生')
const hits = ref([])
const drawerCitation = ref(null)
const adminToken = ref(localStorage.getItem('smartqa-admin-token') || '')

const totalChunks = computed(() => documents.value.reduce((sum, item) => sum + (item.chunk_count || 0), 0))
const categories = computed(() => [...new Set(documents.value.map((item) => item.category))])
const filteredDocuments = computed(() =>
  documents.value.filter((item) => !statusFilter.value || item.status === statusFilter.value),
)

function statusClass(status) {
  return {
    'status-published': status === '已发布',
    'status-draft': status === '草稿',
    'status-expired': status === '已失效' || status === '已下线',
  }
}

function rememberAdminToken() {
  try {
    if (adminToken.value) localStorage.setItem('smartqa-admin-token', adminToken.value)
    else localStorage.removeItem('smartqa-admin-token')
  } catch (error) {
    // Optional.
  }
}

function toast(message) {
  emit('toast', message)
}

async function reload() {
  loading.value = true
  busy.value = true
  try {
    const suffix = query.value.trim() ? `?query=${encodeURIComponent(query.value.trim())}` : ''
    documents.value = await apiRequest(`/api/knowledge/documents${suffix}`)
  } catch (failure) {
    toast(failure.message)
  } finally {
    loading.value = false
    busy.value = false
  }
}

async function reindex() {
  busy.value = true
  try {
    const result = await apiRequest('/api/knowledge/reindex', {
      method: 'POST',
      headers: adminHeaders(adminToken.value),
    })
    toast(`投影已重建：${result.documents} 个版本，${result.chunks} 个切片`)
    await reload()
  } catch (failure) {
    toast(failure.message)
  } finally {
    busy.value = false
  }
}

async function runSearch() {
  if (!searchQuery.value.trim()) return
  searching.value = true
  try {
    hits.value = await apiRequest('/api/knowledge/search', {
      method: 'POST',
      body: {
        query: searchQuery.value.trim(),
        top_k: 5,
        role: searchRole.value,
        campus: searchCampus.value,
        audience: searchAudience.value,
      },
    })
  } catch (failure) {
    toast(failure.message)
  } finally {
    searching.value = false
  }
}

function testDocument(document) {
  searchQuery.value = document.title
  void runSearch()
}

function openHit(hit) {
  drawerCitation.value = {
    chunk_id: hit.chunk_id,
    chunk_key: hit.chunk_key,
    title: hit.document_title,
    heading: hit.heading,
    article: hit.article,
    category: hit.category,
    version: hit.version,
    status: hit.status,
    dept: hit.dept,
    doc_no: hit.doc_no,
    source_url: hit.source_url,
    snippet: hit.snippet,
    source_type: hit.source_type || 'knowledge',
    scope_campus: hit.scope_campus,
    scope_audience: hit.scope_audience,
  }
}

onMounted(reload)
</script>
