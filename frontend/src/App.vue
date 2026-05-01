<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import {
  BookOpen,
  Bot,
  CheckCircle2,
  Code2,
  Database,
  Github,
  Loader2,
  MessageSquareText,
  RefreshCcw,
  Search,
  Send,
  Sparkles,
  Terminal,
  Zap
} from 'lucide-vue-next'
import { getProjects, streamPost } from './api'
import { renderMarkdown } from './markdown'

const repoUrl = ref('https://github.com/tiangolo/fastapi')
const force = ref(false)
const loading = ref(false)
const progress = ref(0)
const statusText = ref('等待输入仓库地址')
const report = ref('')
const selectedProject = ref(null)
const projects = ref([])
const messages = ref([])
const question = ref('')
const asking = ref(false)
const error = ref('')
const activeTab = ref('report')
const transcriptRef = ref(null)

const renderedReport = computed(() => renderMarkdown(report.value))
const currentSummary = computed(() => selectedProject.value?.summary_json || selectedProject.value?.summary || null)
const languageBadges = computed(() => currentSummary.value?.languages?.slice(0, 8) || [])

function scrollChat() {
  nextTick(() => {
    if (transcriptRef.value) transcriptRef.value.scrollTop = transcriptRef.value.scrollHeight
  })
}

async function refreshProjects() {
  try {
    projects.value = await getProjects()
  } catch (err) {
    error.value = err.message
  }
}

async function analyze() {
  if (!repoUrl.value.trim()) return
  loading.value = true
  error.value = ''
  report.value = ''
  selectedProject.value = null
  progress.value = 4
  statusText.value = '连接后端，准备分析'
  messages.value = []

  try {
    await streamPost(
      '/api/analyze/stream',
      { repo_url: repoUrl.value.trim(), force: force.value },
      {
        project(data) {
          selectedProject.value = data.project
        },
        progress(data) {
          progress.value = data.percent || progress.value
          statusText.value = data.message || statusText.value
        },
        done(data) {
          selectedProject.value = data.project
          report.value = data.project.report || ''
          progress.value = 100
          statusText.value = data.cached ? '命中缓存，报告已加载' : '分析完成，报告已缓存'
          refreshProjects()
        },
        error(data) {
          error.value = data.message || '分析失败'
          selectedProject.value = data.project || selectedProject.value
        }
      }
    )
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}

function openProject(project) {
  selectedProject.value = project
  report.value = project.report || ''
  repoUrl.value = project.repo_url
  progress.value = project.status === 'ready' ? 100 : 0
  statusText.value = project.status === 'ready' ? '缓存项目已加载' : project.status
  messages.value = []
  activeTab.value = 'report'
}

async function ask() {
  if (!selectedProject.value?.id || !question.value.trim() || asking.value) return
  const text = question.value.trim()
  question.value = ''
  asking.value = true
  error.value = ''
  activeTab.value = 'chat'
  messages.value.push({ role: 'user', content: text })
  const assistant = { role: 'assistant', content: '' }
  messages.value.push(assistant)
  scrollChat()

  try {
    await streamPost(
      '/api/chat/stream',
      { project_id: selectedProject.value.id, question: text },
      {
        progress(data) {
          statusText.value = data.message || statusText.value
        },
        token(data) {
          assistant.content += data.text || ''
          scrollChat()
        },
        done() {
          statusText.value = '问答完成'
        },
        error(data) {
          assistant.content += `\n\n> ${data.message || '回答失败'}`
        }
      }
    )
  } catch (err) {
    assistant.content += `\n\n> ${err.message}`
  } finally {
    asking.value = false
    scrollChat()
  }
}

onMounted(refreshProjects)
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark"><Code2 :size="22" /></div>
        <div>
          <p>Project Helper</p>
          <span>源码学习助手</span>
        </div>
      </div>

      <section class="panel analyze-panel">
        <label for="repo-url">GitHub 仓库地址</label>
        <div class="input-wrap">
          <Github :size="18" />
          <input
            id="repo-url"
            v-model="repoUrl"
            type="url"
            placeholder="https://github.com/owner/repo"
            @keydown.enter="analyze"
          />
        </div>
        <label class="switch">
          <input v-model="force" type="checkbox" />
          <span>忽略缓存，重新分析</span>
        </label>
        <button class="primary-action" :disabled="loading" @click="analyze">
          <Loader2 v-if="loading" class="spin" :size="18" />
          <Sparkles v-else :size="18" />
          <span>{{ loading ? '分析中' : '开始分析' }}</span>
        </button>
      </section>

      <section class="panel status-panel">
        <div class="status-head">
          <span>分析进度</span>
          <strong>{{ progress }}%</strong>
        </div>
        <div class="progress-track" aria-label="分析进度">
          <div class="progress-bar" :style="{ width: `${progress}%` }"></div>
        </div>
        <p>{{ statusText }}</p>
      </section>

      <section class="history">
        <div class="section-title">
          <Database :size="17" />
          <span>缓存项目</span>
          <button title="刷新缓存列表" @click="refreshProjects"><RefreshCcw :size="15" /></button>
        </div>
        <button
          v-for="project in projects"
          :key="project.id"
          class="history-item"
          :class="{ active: selectedProject?.id === project.id }"
          @click="openProject(project)"
        >
          <span>{{ project.repo_url.replace('https://github.com/', '') }}</span>
          <small>{{ project.status }}</small>
        </button>
      </section>
    </aside>

    <main class="workspace">
      <header class="topbar">
        <div>
          <p class="eyebrow"><Terminal :size="16" /> AI Code Reading Console</p>
          <h1>把陌生开源项目拆成能看懂的地图</h1>
        </div>
        <div class="top-actions">
          <div class="metric">
            <BookOpen :size="18" />
            <span>{{ currentSummary?.file_count || 0 }} files</span>
          </div>
          <div class="metric">
            <Zap :size="18" />
            <span>{{ selectedProject?.status || 'idle' }}</span>
          </div>
        </div>
      </header>

      <p v-if="error" class="error">{{ error }}</p>

      <section v-if="selectedProject" class="summary-strip">
        <div class="summary-card">
          <span>仓库</span>
          <strong>{{ selectedProject.repo_url.replace('https://github.com/', '') }}</strong>
        </div>
        <div class="summary-card">
          <span>入口候选</span>
          <strong>{{ currentSummary?.entrypoints?.length || 0 }}</strong>
        </div>
        <div class="summary-card wide">
          <span>主要语言</span>
          <div class="badges">
            <b v-for="[name, count] in languageBadges" :key="name">{{ name }} · {{ count }}</b>
          </div>
        </div>
      </section>

      <nav class="tabs" aria-label="内容视图">
        <button :class="{ active: activeTab === 'report' }" @click="activeTab = 'report'">
          <BookOpen :size="17" /> 分析报告
        </button>
        <button :class="{ active: activeTab === 'chat' }" @click="activeTab = 'chat'">
          <MessageSquareText :size="17" /> 源码问答
        </button>
      </nav>

      <section v-show="activeTab === 'report'" class="report-surface">
        <div v-if="!report" class="empty-state">
          <Search :size="42" />
          <h2>输入仓库地址后开始生成报告</h2>
          <p>系统会克隆项目、扫描依赖和目录结构，并把进度实时推送到这里。</p>
        </div>
        <article v-else class="markdown-body" v-html="renderedReport"></article>
      </section>

      <section v-show="activeTab === 'chat'" class="chat-surface">
        <div ref="transcriptRef" class="transcript">
          <div v-if="messages.length === 0" class="empty-state compact">
            <Bot :size="38" />
            <h2>问源码里的任何问题</h2>
            <p>例如：项目从哪里启动？登录逻辑在哪？某个函数负责什么？</p>
          </div>
          <div v-for="(message, index) in messages" :key="index" class="message" :class="message.role">
            <div class="avatar">
              <Bot v-if="message.role === 'assistant'" :size="18" />
              <CheckCircle2 v-else :size="18" />
            </div>
            <div class="bubble markdown-body" v-html="renderMarkdown(message.content)"></div>
          </div>
        </div>
        <form class="composer" @submit.prevent="ask">
          <input
            v-model="question"
            :disabled="!selectedProject || asking"
            placeholder="问一个和源码有关的问题..."
          />
          <button :disabled="!selectedProject || asking || !question.trim()" title="发送问题">
            <Loader2 v-if="asking" class="spin" :size="18" />
            <Send v-else :size="18" />
          </button>
        </form>
      </section>
    </main>
  </div>
</template>
