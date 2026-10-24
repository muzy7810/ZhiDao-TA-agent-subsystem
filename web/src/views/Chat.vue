<template>
  <el-container class="chat-page">
    <!-- 左侧：会话列表 -->
    <el-aside width="270px" class="sidebar">
      <div class="side-header">
        <div class="brand">智导</div>
        <div class="team-name" v-if="team">{{ team.team_no }} · {{ team.name }}</div>
      </div>
      <div class="nav-links">
        <router-link to="/chat" class="nav-link">💬 智能会话</router-link>
        <router-link to="/team" class="nav-link">👥 我的课题组</router-link>
        <router-link to="/plan" class="nav-link">📋 研究规划</router-link>
        <router-link to="/progress" class="nav-link">📈 本组进度</router-link>
        <router-link to="/notifications" class="nav-link">🔔 站内提醒 <el-badge v-if="unreadCount" :value="unreadCount" /></router-link>
        <router-link to="/faq" class="nav-link">❓ 常见问题</router-link>
      </div>
      <el-button type="primary" class="new-btn" @click="newChat">＋ 新会话</el-button>
      <el-input
        v-model="searchKw"
        class="session-search"
        placeholder="搜索会话标题 / 内容"
        size="small"
        clearable
        :prefix-icon="Search"
        @input="onSearch"
      />
      <div class="session-list">
        <template v-if="pageLoading">
          <el-skeleton v-for="n in 3" :key="n" :rows="1" animated style="margin-bottom: 16px" />
        </template>
        <template v-else>
          <div
            v-for="s in sessions"
            :key="s.id"
            class="session-item"
            :class="{
              active: s.id === currentSessionId,
              archived: s.status === 'archived',
            }"
            @click="openSession(s.id)"
          >
            <div class="s-title">{{ s.title }}</div>
            <div class="s-meta">
              <span>{{ s.created_by }}</span>
              <span>{{ fmtTime(s.updated_at) }}</span>
              <el-tag v-if="s.status === 'archived'" size="small" type="info">已归档</el-tag>
              <el-tag v-else size="small" type="success" effect="plain">组内共享</el-tag>
            </div>
            <div class="s-actions">
              <el-button link size="small" @click.stop="archiveSession(s, s.status === 'active')">
                {{ s.status === 'active' ? '归档' : '恢复' }}
              </el-button>
            </div>
          </div>
          <el-empty
            v-if="!sessions.length"
            :description="searchKw ? '无匹配会话' : '暂无会话'"
            :image-size="60"
          />
        </template>
      </div>
      <div class="side-footer">
        <span>{{ auth.user?.real_name }}（{{ auth.roleLabel }}）</span>
        <el-button link type="danger" @click="onLogout">退出</el-button>
      </div>
    </el-aside>

    <!-- 右侧：聊天区 -->
    <el-main class="main">
      <!-- 9 角色快捷入口 -->
      <div class="persona-bar">
        <el-button :type="!consultPicked.length ? 'primary' : ''" @click="consultPicked = []"
          >自动分配</el-button
        >
        <span class="consult-hint">可选 1–4 个角色；留空由调度者判断</span>
        <div
          v-for="p in personas"
          :key="p.role_code"
          class="persona"
          :class="{ picked: isPicked(p) }"
          :title="`${p.role_name}：${p.description}`"
          @click="pickRole(p)"
        >
          <div class="avatar" :style="{ background: roleColor(p.role_code) }">
            {{ roleEmoji(p.role_code) }}
          </div>
          <div class="p-name">{{ p.role_name }}</div>
        </div>
      </div>

      <el-alert v-if="dispatchNotice" :title="dispatchNotice" type="info" :closable="false" />
      <!-- 消息区 -->
      <div class="messages" ref="msgBox">
        <div v-if="pageLoading || msgLoading" class="msg-skeleton">
          <el-skeleton :rows="2" animated style="width: 55%; margin-bottom: 20px" />
          <el-skeleton
            :rows="4"
            animated
            style="width: 55%; margin-bottom: 20px; margin-left: auto"
          />
          <el-skeleton :rows="2" animated style="width: 55%" />
        </div>
        <el-empty
          v-else-if="!messages.length"
          description="向你的虚拟研发团队提问，调度者会自动路由到合适角色"
        />
        <div
          v-for="(m, i) in messages"
          :key="i"
          class="msg-row"
          :class="m.sender === 'user' ? 'right' : 'left'"
        >
          <div class="bubble" :class="m.sender">
            <div v-if="m.sender === 'agent'" class="route-tag">
              <el-tag size="small" :type="forcedType(m)">{{ m.role_name || roleLabel(m) }}</el-tag>
              <span class="route-desc">{{ routeDesc(m) }}</span>
            </div>
            <div v-if="m.content" class="content" v-html="render(m.content)"></div>
            <div v-else-if="m.streaming" class="typing">思考中…</div>
            <div v-if="m.error" class="err">{{ m.error }}</div>
          </div>
        </div>
      </div>

      <!-- 输入区 -->
      <div class="input-bar">
        <div v-if="consultPicked.length" class="consult-tags">
          <el-tag
            v-for="p in consultPicked"
            :key="p.role_code"
            closable
            type="warning"
            @close="removePicked(p)"
          >
            {{ p.role_name }}
          </el-tag>
          <span class="consult-hint"
            >已选 {{ consultPicked.length }}/4，多个角色时调度者会汇总</span
          >
        </div>
        <el-input
          v-model="input"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 6 }"
          placeholder="输入问题，Enter 发送 / Shift+Enter 换行"
          :disabled="sending"
          @keydown.enter.exact.prevent="send"
        />
        <el-button
          type="primary"
          class="send-btn"
          :loading="sending"
          :disabled="!input.trim()"
          @click="send"
        >
          {{ consultPicked.length > 1 ? '发起会诊' : '发送' }}
        </el-button>
      </div>
    </el-main>
  </el-container>
</template>

<script setup>
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js'
import { nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, detail, http } from '../api'
import { workflows } from '../api/workflows'
import { streamChat } from '../api/chat'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const unreadCount=ref(0)
async function loadUnread(){try{unreadCount.value=(await http.get('/notifications/unread-count')).data.unread_count}catch{unreadCount.value=0}}
let unreadTimer
onMounted(()=>{loadUnread();unreadTimer=window.setInterval(()=>{if(document.visibilityState==='visible')loadUnread()},30000);window.addEventListener('focus',loadUnread);window.addEventListener('notifications-changed',loadUnread)})
onUnmounted(()=>{window.clearInterval(unreadTimer);window.removeEventListener('focus',loadUnread);window.removeEventListener('notifications-changed',loadUnread)})
const team = ref(null)
const personas = ref([])
const sessions = ref([])
const currentSessionId = ref(null)
const messages = ref([])
const input = ref('')
const sending = ref(false)
const msgBox = ref(null)
const pageLoading = ref(false)
const msgLoading = ref(false)
const consultPicked = ref([])
const searchKw = ref('')
const dispatchNotice = ref('')
let searchTimer = null

const ROLE_EMOJI = {
  dispatcher: '🧭',
  pm: '📋',
  project_manager: '🗓️',
  frontend: '🖥️',
  backend: '⚙️',
  algorithm: '🧠',
  test: '🧪',
  ui: '🎨',
  deploy: '🚀',
  faq: '❓',
}
const ROLE_COLOR = {
  dispatcher: '#6b7280',
  pm: '#8b5cf6',
  project_manager: '#0ea5e9',
  frontend: '#10b981',
  backend: '#3b82f6',
  algorithm: '#f59e0b',
  test: '#ef4444',
  ui: '#ec4899',
  deploy: '#14b8a6',
  faq: '#909399',
}
const ROUTE_DESC = {
  forced: '定向咨询',
  l1: '规则路由',
  l3: 'AI 路由',
  keep: '上下文延续',
  fallback: '默认角色',
  faq: '常见问题库命中',
  consult: '多角色会诊',
  auto: '自动分配',
}

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  highlight(code, lang) {
    if (lang && hljs.getLanguage(lang)) {
      try {
        return `<pre><code class="hljs">${hljs.highlight(code, { language: lang }).value}</code></pre>`
      } catch {
        /* fallthrough */
      }
    }
    return `<pre><code class="hljs">${md.utils.escapeHtml(code)}</code></pre>`
  },
})
const render = (text) => md.render(text || '')

const roleEmoji = (code) => ROLE_EMOJI[code] || '🤖'
const roleColor = (code) => ROLE_COLOR[code] || '#6b7280'
const roleLabel = (m) => m.role_name || 'AI 助教'
const forcedType = () => 'primary'
const routeDesc = (m) => (m.route_source && ROUTE_DESC[m.route_source]) || ''
const fmtTime = (iso) =>
  iso
    ? new Date(iso).toLocaleString('zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      })
    : ''
const scrollBottom = () =>
  nextTick(() => {
    if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight
  })

async function loadData() {
  pageLoading.value = true
  try {
    const [teamRes, personaRes, sessionRes] = await Promise.all([
      api.getMyTeam(),
      api.getPersonas(),
      api.listSessions(true, searchKw.value),
    ])
    team.value = teamRes.data.teams[0] || null
    personas.value = personaRes.data
    sessions.value = sessionRes.data
  } catch (e) {
    ElMessage.error(detail(e, '数据加载失败，请刷新重试'))
  } finally {
    pageLoading.value = false
  }
}

function onSearch() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(refreshSessions, 300)
}

function newChat() {
  if (sending.value) return
  currentSessionId.value = null
  dispatchNotice.value = ''
  consultPicked.value = []
  messages.value = []
}

async function openSession(id) {
  if (sending.value) return
  msgLoading.value = true
  try {
    const { data } = await api.getMessages(id)
    currentSessionId.value = id
    messages.value = data.map((m) => ({
      sender: m.sender === 'user' ? 'user' : 'agent',
      content: m.content,
      role_code: m.agent_role,
      role_name: m.role_name,
      route_source: m.route_source,
    }))
    scrollBottom()
  } catch (e) {
    ElMessage.error(detail(e, '会话历史加载失败'))
  } finally {
    msgLoading.value = false
  }
}

async function refreshSessions() {
  try {
    const { data } = await api.listSessions(true, searchKw.value)
    sessions.value = data
  } catch {
    /* ignore */
  }
}

function archiveSession(s, toArchive) {
  api
    .patchSession(s.id, { status: toArchive ? 'archived' : 'active' })
    .then(() => {
      ElMessage.success(toArchive ? '已归档' : '已恢复')
      refreshSessions()
    })
    .catch((e) => ElMessage.error(detail(e, '操作失败')))
}

function isPicked(p) {
  return p.role_code === 'dispatcher'
    ? !consultPicked.value.length
    : consultPicked.value.some((x) => x.role_code === p.role_code)
}
function removePicked(p) {
  consultPicked.value = consultPicked.value.filter((x) => x.role_code !== p.role_code)
}
function pickRole(p) {
  if (sending.value) return
  if (p.role_code === 'dispatcher') {
    consultPicked.value = []
    return
  }
  if (isPicked(p)) removePicked(p)
  else if (consultPicked.value.length >= 4) ElMessage.warning('最多选择 4 个角色')
  else consultPicked.value.push(p)
}

async function send() {
  const text = input.value.trim()
  if (!text || sending.value) return
  sending.value = true
  let selected = consultPicked.value.map((p) => p.role_code)
  try {
    if (selected.length) {
      const { data } = await workflows.dispatch({
        message: text,
        session_id: currentSessionId.value,
        role_code: selected.length === 1 ? selected[0] : null,
        consult_roles: selected.length > 1 ? selected : [],
      })
      dispatchNotice.value = data.reason
      if (data.mismatch) {
        try {
          await ElMessageBox.confirm(
            data.reason + '。当前选择可能不匹配，是否使用推荐角色？',
            '角色匹配提醒',
            {
              confirmButtonText: '使用推荐角色',
              cancelButtonText: '保留我的选择',
              distinguishCancelAndClose: true,
            }
          )
          selected = data.roles
        } catch (action) {
          if (action === 'close') {
            sending.value = false
            return
          }
        }
      }
    }
  } catch (e) {
    sending.value = false
    ElMessage.error(detail(e, '角色判断失败，请重试'))
    return
  }
  const consultRoles = selected.length > 1 ? selected : null
  input.value = ''
  sending.value = true
  messages.value.push({ sender: 'user', content: text })
  // 单轮/定向：预建气泡；会诊：由 segment 事件逐段建气泡
  let cur = null
  if (!consultRoles) {
    cur = reactive({
      sender: 'agent',
      content: '',
      streaming: true,
      role_code: null,
      role_name: null,
      route_source: null,
    })
    messages.value.push(cur)
  }
  scrollBottom()

  streamChat(
    {
      session_id: currentSessionId.value,
      message: text,
      role_code: selected.length === 1 ? selected[0] : null,
      consult_roles: consultRoles ?? [],
    },
    {
      onNotice(m) {
        dispatchNotice.value = m.reason + (m.mismatch ? '；已保留本轮指定角色' : '')
      },
      onMeta(m) {
        if (m.route.source === 'consult' && cur && !cur.content) {
          messages.value = messages.value.filter((x) => x !== cur)
          cur = null
        }
        currentSessionId.value = m.session_id
        if (cur && m.route.source !== 'consult') {
          cur.role_code = m.route.role_code
          cur.role_name = m.route.role_name
          cur.route_source = m.route.source
        }
      },
      onSegment(seg) {
        if (cur) cur.streaming = false
        cur = reactive({
          sender: 'agent',
          content: '',
          streaming: true,
          role_code: seg.role_code,
          role_name: seg.summary ? `${seg.role_name} · 汇总` : seg.role_name,
          route_source: 'consult',
        })
        messages.value.push(cur)
        scrollBottom()
      },
      onDelta(t) {
        if (!cur) {
          cur = reactive({
            sender: 'agent',
            content: '',
            streaming: true,
            role_code: null,
            role_name: null,
            route_source: null,
          })
          messages.value.push(cur)
        }
        cur.content += t
        scrollBottom()
      },
      onDone() {
        if (cur) cur.streaming = false
        sending.value = false
        consultPicked.value = []
        refreshSessions()
      },
      onError(msg) {
        if (cur) {
          cur.streaming = false
          cur.error = msg
        } else {
          messages.value.push({ sender: 'agent', content: '', error: msg })
        }
        sending.value = false
      },
    }
  )
}

function onLogout() {
  auth.logout()
  router.push('/login')
}

onMounted(loadData)
</script>

<style scoped>
.chat-page {
  height: 100vh;
}
.sidebar {
  border-right: 1px solid #e4e7ed;
  display: flex;
  flex-direction: column;
  background: #fafbfc;
  padding: 14px 12px;
}
.side-header {
  margin-bottom: 12px;
}
.brand {
  font-size: 20px;
  font-weight: 700;
}
.team-name {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}
.nav-links {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 12px;
}
.nav-link {
  font-size: 13px;
  color: #606266;
  text-decoration: none;
  padding: 6px 10px;
  border-radius: 6px;
}
.nav-link:hover {
  background: #ecf5ff;
}
.nav-link.router-link-active {
  background: #d9ecff;
  color: #409eff;
  font-weight: 600;
}
.new-btn {
  width: 100%;
  margin-bottom: 8px;
}
.session-search {
  margin-bottom: 10px;
}
.session-list {
  flex: 1;
  overflow-y: auto;
}
.session-item {
  padding: 8px 10px;
  border-radius: 8px;
  cursor: pointer;
  position: relative;
  margin-bottom: 4px;
}
.session-item:hover {
  background: #ecf5ff;
}
.session-item.active {
  background: #d9ecff;
}
.session-item.archived {
  opacity: 0.6;
}
.s-title {
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.s-meta {
  font-size: 11px;
  color: #909399;
  display: flex;
  gap: 6px;
  align-items: center;
  margin-top: 3px;
}
.s-actions {
  position: absolute;
  right: 8px;
  top: 8px;
  display: none;
}
.session-item:hover .s-actions {
  display: block;
}
.side-footer {
  border-top: 1px solid #e4e7ed;
  padding-top: 10px;
  font-size: 12px;
  color: #606266;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.main {
  display: flex;
  flex-direction: column;
  padding: 0;
}
.persona-bar {
  display: flex;
  gap: 14px;
  padding: 10px 20px;
  border-bottom: 1px solid #e4e7ed;
  overflow-x: auto;
}
.persona {
  text-align: center;
  cursor: pointer;
  flex-shrink: 0;
}
.picked .avatar {
  outline: 3px solid #409eff;
}
.avatar {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22px;
  color: #fff;
}
.p-name {
  font-size: 11px;
  color: #606266;
  margin-top: 3px;
}
.messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px 15%;
  background: #f5f7fa;
}
.msg-row {
  display: flex;
  margin-bottom: 14px;
}
.msg-row.right {
  justify-content: flex-end;
}
.bubble {
  max-width: 80%;
  border-radius: 10px;
  padding: 10px 14px;
  font-size: 14px;
  line-height: 1.65;
}
.bubble.user {
  background: #409eff;
  color: #fff;
}
.bubble.agent {
  background: #fff;
  border: 1px solid #e4e7ed;
}
.route-tag {
  margin-bottom: 6px;
  display: flex;
  align-items: center;
  gap: 6px;
}
.route-desc {
  font-size: 11px;
  color: #909399;
}
.content :deep(p) {
  margin: 4px 0;
}
.content :deep(pre) {
  background: #f6f8fa;
  border-radius: 6px;
  padding: 10px;
  overflow-x: auto;
}
.content :deep(code) {
  font-family: Consolas, Monaco, monospace;
  font-size: 13px;
}
.content :deep(table) {
  border-collapse: collapse;
}
.content :deep(th),
.content :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 4px 10px;
}
.typing {
  color: #909399;
}
.err {
  color: #f56c6c;
  margin-top: 6px;
  font-size: 13px;
}
.consult-toggle {
  flex-shrink: 0;
  margin-right: 2px;
}
.consult-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  flex-wrap: wrap;
}
.consult-hint {
  font-size: 12px;
  color: #909399;
}
.input-bar {
  padding: 12px 15%;
  border-top: 1px solid #e4e7ed;
  position: relative;
}
.send-btn {
  position: absolute;
  right: calc(15% + 10px);
  bottom: 20px;
}
</style>
