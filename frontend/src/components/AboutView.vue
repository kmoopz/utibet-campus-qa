<template>
  <div class="page about-page">
    <div class="page-head">
      <div>
        <h1>系统说明</h1>
        <p>一个面向高校制度/业务问答的可信 Agent：先检索与过滤，再生成与核验；答案、依据、版本和权限都可追溯。</p>
      </div>
      <div class="page-actions">
        <a class="btn" href="/docs" target="_blank" rel="noreferrer">打开 API 文档 ↗</a>
      </div>
    </div>

    <section class="panel hero-panel">
      <div class="panel-body about-hero">
        <div>
          <span class="tag brand">V2.0 · 西藏大学校园资料</span>
          <h2>不是“让模型自由发挥”，而是让制度问答有证据边界</h2>
          <p>
            以 {{ meta?.brand || '西藏大学校园问答' }} 的知识目录为事实源，LangGraph 把问题理解、条件核对、检索、
            证据评估、生成和核验串成可观测流程；MySQL 保存会话、意图、引用与反馈，用于持续评估。
          </p>
        </div>
        <div class="about-badges">
          <span>LangGraph</span>
          <span>LangChain Prompt</span>
          <span>BM25 + 硬过滤</span>
          <span>SSE</span>
          <span>MySQL</span>
        </div>
      </div>
    </section>

    <div class="grid-2">
      <section class="panel">
        <div class="panel-head"><div><h2>一次问答怎么发生</h2><p>每一步都可在回答下方展开轨迹</p></div></div>
        <div class="panel-body">
          <ol class="flow-list">
            <li><b>理解问题</b>：抽取校区、受众、年份与业务主题；短追问结合历史补全。</li>
            <li><b>条件核对</b>：问题缺少校区/受众等必要条件时先追问，不硬答。</li>
            <li><b>检索</b>：只在当前角色可见、已发布、处于生效期的版本中做 BM25；标题/条款/关键词共同打分。</li>
            <li><b>证据评估</b>：无证据→拒答；条件不足→澄清；同一主题相反结论→冲突提示，不替用户选择。</li>
            <li><b>生成</b>：提示词要求“只用证据、逐句 [E#] 引用、金额/时限原文照录”。</li>
            <li><b>核验与落库</b>：将 [E#] 映射为用户可见的 [n]，保存引用、模型、温度、延迟与反馈。</li>
          </ol>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head"><div><h2>LangGraph 编排</h2><p>不是一条直线，而是带条件边的可信问答图</p></div></div>
        <div class="panel-body">
          <pre class="graph-code">START
  → understand
  → check_conditions ──(缺条件)──→ clarify → END
  → retrieve ──(无证据)──→ no_evidence → END
  → assess ──(冲突)──→ conflict → END
           └─(资料不足)──→ insufficient → END
  → compose → verify → END</pre>
          <p class="hint">
            默认仅 <code>compose</code> 调用一次大模型；理解、冲突判断与核验用确定性规则，
            降低制度问答的幻觉和延迟。图节点轨迹会通过 SSE 的 <code>graph</code> 事件实时回传。
          </p>
        </div>
      </section>
    </div>

    <div class="grid-2">
      <section class="panel">
        <div class="panel-head"><div><h2>提示词工程</h2><p>四条约束，直接决定答案是否可用</p></div></div>
        <div class="panel-body">
          <ul class="governance-list">
            <li><b>证据闭包</b>：只能使用给定片段，不得补充常识。</li>
            <li><b>逐句引用</b>：结论后用 [E1]、[E2] 标注来源；服务端统一改号。</li>
            <li><b>版本优先</b>：资料冲突时以最新且仍在生效的版本为准；无法判断则报告冲突。</li>
            <li><b>原文照录</b>：金额、天数、比例、审批层级不得换算或概括。</li>
          </ul>
          <p class="hint">完整模板见 <code>backend/app/campus_core/llm/prompts.py</code>。</p>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head"><div><h2>模型切换与温度</h2><p>把“模型选择”做成可观测实验，而不是隐藏参数</p></div></div>
        <div class="panel-body">
          <p>
            顶部工具栏可以选择可用模型（DashScope Qwen / 本地检索模板），并调节 0.0–1.5 的温度。
            每次回答会把模型、温度、延迟与依据状态写入 MySQL，数据看板按模型和温度区间聚合。
          </p>
          <div class="temp-scale">
            <span><b>0.0–0.3</b> 稳定严谨 · 制度/金额/时限</span>
            <span><b>0.4–0.7</b> 平衡 · 多条款归纳</span>
            <span><b>0.8–1.5</b> 发散 · 不建议用于政策引用</span>
          </div>
          <p class="hint">新增模型只需配置 <code>LLM_EXTRA_MODELS</code>（JSON），不需要改前端代码。</p>
        </div>
      </section>
    </div>

    <section class="panel">
      <div class="panel-head"><div><h2>数据治理与边界</h2><p>这套系统为什么更适合高校业务问答</p></div></div>
      <div class="panel-body">
        <div class="governance-grid">
          <div><b>版本</b><p>每个文件/FAQ 有 version、状态、生效区间；旧版与草稿不参与回答。</p></div>
          <div><b>权限</b><p>按角色硬过滤；受限台账对师生用户完全不可见，而不是“提示不要看”。</p></div>
          <div><b>范围</b><p>校区与受众范围参与过滤；条件不足先追问，避免跨校区误答。</p></div>
          <div><b>可追溯</b><p>引用包含文号、条款、版本、部门、生效期与官网链接；可回到原文核对。</p></div>
        </div>
        <p class="demo-notice">{{ meta?.notice || '知识库为示例文档，仅用于验证交互与检索，不代表学校实际规定。' }}</p>
      </div>
    </section>
  </div>
</template>

<script setup>
defineProps({ meta: { type: Object, default: null } })
</script>
