<template>
  <el-container
    @keydown.esc="sessionPanel = false"
    class="chat-page"
    :class="{ 'sessions-open': sessionPanel }"
  >
    <button
      v-if="sessionPanel"
      class="session-backdrop"
      aria-label="关闭会话列表"
      @click="sessionPanel = false"
    />
    <!-- 左侧：会话列表 -->
    <el-aside width="248px" class="sidebar" aria-label="会话历史">
      <div class="side-header">
        <div class="session-heading">
          <strong>会话历史</strong
          ><el-button
            text
            class="close-sessions"
            aria-label="关闭会话列表"
            @click="sessionPanel = false"
            >关闭</el-button
          >
        </div>
        <div class="team-name" v-if="team">
          {{ team.team_no }} · {{ team.name }}
        </div>
      </div>

      <el-button type="primary" class="new-btn" @click="newChat"
        >＋ 新会话</el-button
      >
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
          <el-skeleton
            v-for="n in 3"
            :key="n"
            :rows="1"
            animated
            style="margin-bottom: 16px"
          />
        </template>
        <template v-else>
          <div
            v-for="s in sessions"
            :key="s.id"
            class="session-item"
            tabindex="0"
            role="button"
            :aria-label="'打开会话：' + s.title"
            :aria-current="s.id === currentSessionId ? 'true' : undefined"
            @keydown.enter.self="openSession(s.id)"
            @keydown.space.self.prevent="openSession(s.id)"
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
              <el-tag v-if="s.status === 'archived'" size="small" type="info"
                >已归档</el-tag
              >
              <el-tag v-else size="small" type="success" effect="plain"
                >组内共享</el-tag
              >
            </div>
            <div class="s-actions">
              <el-button
                link
                size="small"
                @click.stop="archiveSession(s, s.status === 'active')"
              >
                {{ s.status === "active" ? "归档" : "恢复" }}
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
      <p class="shared-note">
        同组成员共享会话历史。请勿提交密码、密钥等敏感资料。
      </p>
    </el-aside>

    <!-- 右侧：聊天区 -->
    <el-main class="main" role="region" aria-label="智能会话区"
      ><div class="chat-heading">
        <div>
          <h1>智能会话</h1>
          <p>
            {{
              team
                ? team.team_no + " · " + team.name
                : "与虚拟研发团队一起解决项目问题"
            }}
          </p>
        </div>
        <el-button class="open-sessions" @click="sessionPanel = true"
          >会话历史</el-button
        >
      </div>
      <!-- 9 角色快捷入口 -->
      <div class="consult-toolbar">
        <el-tag effect="plain">{{
          consultPicked.length > 1
            ? "多角色会诊"
            : consultPicked.length
              ? "定向咨询"
              : "自动分配"
        }}</el-tag
        ><span class="consult-hint">{{
          consultPicked.length
            ? "已选 " + consultPicked.length + " / 4 个角色"
            : "调度者会根据问题选择合适角色"
        }}</span
        ><el-button
          text
          :disabled="sending"
          :aria-expanded="rolesExpanded"
          aria-controls="role-choices"
          @click="rolesExpanded = !rolesExpanded"
          >{{ rolesExpanded ? "收起角色" : "选择专业角色" }}</el-button
        >
      </div>
      <div v-if="rolesExpanded" id="role-choices" class="persona-bar">
        <el-button
          :disabled="sending"
          :type="!consultPicked.length ? 'primary' : 'default'"
          :aria-pressed="!consultPicked.length"
          @click="consultPicked = []"
          >自动分配</el-button
        ><el-button
          v-for="p in personas.filter((p) => p.role_code !== 'dispatcher')"
          :key="p.role_code"
          :disabled="sending"
          :type="isPicked(p) ? 'primary' : 'default'"
          :plain="isPicked(p)"
          :aria-pressed="isPicked(p)"
          :title="p.description"
          @click="pickRole(p)"
          >{{ p.role_name }}</el-button
        >
        <p class="consult-hint">
          最多选择4个角色；选择多个时分段回答并由调度者汇总。
        </p>
      </div>

      <el-alert
        v-if="loadError"
        :title="loadError"
        type="error"
        :closable="false"
      /><el-button v-if="loadError" @click="loadData">重新加载会话</el-button>
      <el-alert
        v-else-if="!pageLoading && !team"
        title="尚未加入课题组，请联系教师完成教学编组后使用组内会话。"
        type="info"
        :closable="false"
      />
      <el-alert
        v-if="dispatchNotice"
        :title="dispatchNotice"
        type="info"
        :closable="false"
      />
      <!-- 消息区 -->
      <div
        class="messages"
        ref="msgBox"
        aria-label="会话消息"
        :aria-busy="sending"
      >
        <div v-if="pageLoading || msgLoading" class="msg-skeleton">
          <el-skeleton
            :rows="2"
            animated
            style="width: 55%; margin-bottom: 20px"
          />
          <el-skeleton
            :rows="4"
            animated
            style="width: 55%; margin-bottom: 20px; margin-left: auto"
          />
          <el-skeleton :rows="2" animated style="width: 55%" />
        </div>
        <el-empty
          v-else-if="!messages.length"
          :description="
            team
              ? '向你的虚拟研发团队提问，调度者会自动路由到合适角色'
              : '加入课题组后，在这里与虚拟研发团队讨论项目'
          "
        />
        <div
          v-for="(m, i) in messages"
          :key="i"
          class="msg-row"
          :class="m.sender === 'user' ? 'right' : 'left'"
        >
          <div class="bubble" :class="m.sender">
            <div v-if="m.sender === 'agent'" class="route-tag">
              <el-tag size="small" :type="forcedType(m)">{{
                m.role_name || roleLabel(m)
              }}</el-tag>
              <span class="route-desc">{{ routeDesc(m) }}</span>
            </div>
            <div
              v-if="m.content"
              class="content"
              v-html="render(m.content)"
            ></div>
            <div v-else-if="m.streaming" class="typing">思考中…</div>
            <div v-if="m.error" class="err">{{ m.error }}</div>
          </div>
        </div>
      </div>

      <!-- 输入区 -->
      <div class="input-bar">
        <label class="field-label" for="chat-message">你的问题</label>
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
          id="chat-message"
          v-model="input"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 6 }"
          placeholder="输入问题，Enter 发送 / Shift+Enter 换行"
          :disabled="sending || !team"
          @keydown.enter.exact.prevent="send"
        />
        <el-button
          type="primary"
          class="send-btn"
          :loading="sending"
          :disabled="!input.trim() || !team"
          @click="send"
        >
          {{ consultPicked.length > 1 ? "发起会诊" : "发送" }}
        </el-button>
        <p class="input-hint">
          AI回答需结合项目实际核实。Enter发送，Shift+Enter换行。
        </p>
      </div>
    </el-main>
  </el-container>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { ElMessage, ElMessageBox } from "element-plus";
import { Search } from "@element-plus/icons-vue";
import MarkdownIt from "markdown-it";
import hljs from "highlight.js/lib/common";
import { nextTick, onMounted, onUnmounted, reactive, ref } from "vue";
import { api, detail } from "../api";
import { workflows } from "../api/workflows";
import { streamChat } from "../api/chat";

const sessionPanel = ref(false),
  rolesExpanded = ref(false),
  loadError = ref("");
onUnmounted(() => clearTimeout(searchTimer));
const team = ref(null);
const personas = ref([]);
const sessions = ref([]);
const currentSessionId = ref(null);
const messages = ref([]);
const input = ref("");
const sending = ref(false);
const msgBox = ref(null);
const pageLoading = ref(false);
const msgLoading = ref(false);
const consultPicked = ref([]);
const searchKw = ref("");
const dispatchNotice = ref("");
let searchTimer = null;

const ROUTE_DESC = {
  forced: "定向咨询",
  l1: "规则路由",
  l3: "AI 路由",
  keep: "上下文延续",
  fallback: "默认角色",
  faq: "常见问题库命中",
  consult: "多角色会诊",
  auto: "自动分配",
};

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  highlight(code, lang) {
    if (lang && hljs.getLanguage(lang)) {
      try {
        return `<pre><code class="hljs">${hljs.highlight(code, { language: lang }).value}</code></pre>`;
      } catch {
        /* fallthrough */
      }
    }
    return `<pre><code class="hljs">${md.utils.escapeHtml(code)}</code></pre>`;
  },
});
const render = (text) => md.render(text || "");

const roleLabel = (m) => m.role_name || "AI 助教";
const forcedType = () => "primary";
const routeDesc = (m) => (m.route_source && ROUTE_DESC[m.route_source]) || "";
const fmtTime = (iso) =>
  formatTime(iso, {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
const scrollBottom = () =>
  nextTick(() => {
    if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight;
  });

async function loadData() {
  pageLoading.value = true;
  try {
    loadError.value = "";
    team.value = (await api.getMyTeam()).data.teams[0] || null;
    if (!team.value) {
      personas.value = [];
      sessions.value = [];
      return;
    }
    const [personaRes, sessionRes] = await Promise.all([
      api.getPersonas(),
      api.listSessions(true, searchKw.value),
    ]);
    personas.value = personaRes.data;
    sessions.value = sessionRes.data;
  } catch (e) {
    loadError.value = detail(e, "数据加载失败，请重试");
  } finally {
    pageLoading.value = false;
  }
}

function onSearch() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(refreshSessions, 300);
}

function newChat() {
  if (sending.value) return;
  sessionPanel.value = false;
  currentSessionId.value = null;
  dispatchNotice.value = "";
  consultPicked.value = [];
  messages.value = [];
}

async function openSession(id) {
  if (sending.value) return;
  sessionPanel.value = false;
  msgLoading.value = true;
  try {
    const { data } = await api.getMessages(id);
    currentSessionId.value = id;
    messages.value = data.map((m) => ({
      sender: m.sender === "user" ? "user" : "agent",
      content: m.content,
      role_code: m.agent_role,
      role_name: m.role_name,
      route_source: m.route_source,
    }));
    scrollBottom();
  } catch (e) {
    ElMessage.error(detail(e, "会话历史加载失败"));
  } finally {
    msgLoading.value = false;
  }
}

async function refreshSessions() {
  try {
    const { data } = await api.listSessions(true, searchKw.value);
    sessions.value = data;
  } catch {
    /* ignore */
  }
}

function archiveSession(s, toArchive) {
  api
    .patchSession(s.id, { status: toArchive ? "archived" : "active" })
    .then(() => {
      ElMessage.success(toArchive ? "已归档" : "已恢复");
      refreshSessions();
    })
    .catch((e) => ElMessage.error(detail(e, "操作失败")));
}

function isPicked(p) {
  return p.role_code === "dispatcher"
    ? !consultPicked.value.length
    : consultPicked.value.some((x) => x.role_code === p.role_code);
}
function removePicked(p) {
  consultPicked.value = consultPicked.value.filter(
    (x) => x.role_code !== p.role_code,
  );
}
function pickRole(p) {
  if (sending.value) return;
  if (p.role_code === "dispatcher") {
    consultPicked.value = [];
    return;
  }
  if (isPicked(p)) removePicked(p);
  else if (consultPicked.value.length >= 4)
    ElMessage.warning("最多选择 4 个角色");
  else consultPicked.value.push(p);
}

async function send() {
  const text = input.value.trim();
  if (!text || sending.value || !team.value) return;
  sending.value = true;
  let selected = consultPicked.value.map((p) => p.role_code);
  try {
    if (selected.length) {
      const { data } = await workflows.dispatch({
        message: text,
        session_id: currentSessionId.value,
        role_code: selected.length === 1 ? selected[0] : null,
        consult_roles: selected.length > 1 ? selected : [],
      });
      dispatchNotice.value = data.reason;
      if (data.mismatch) {
        try {
          await ElMessageBox.confirm(
            data.reason + "。当前选择可能不匹配，是否使用推荐角色？",
            "角色匹配提醒",
            {
              confirmButtonText: "使用推荐角色",
              cancelButtonText: "保留我的选择",
              distinguishCancelAndClose: true,
            },
          );
          selected = data.roles;
        } catch (action) {
          if (action === "close") {
            sending.value = false;
            return;
          }
        }
      }
    }
  } catch (e) {
    sending.value = false;
    ElMessage.error(detail(e, "角色判断失败，请重试"));
    return;
  }
  const consultRoles = selected.length > 1 ? selected : null;
  input.value = "";
  sending.value = true;
  messages.value.push({ sender: "user", content: text });
  // 单轮/定向：预建气泡；会诊：由 segment 事件逐段建气泡
  let cur = null;
  if (!consultRoles) {
    cur = reactive({
      sender: "agent",
      content: "",
      streaming: true,
      role_code: null,
      role_name: null,
      route_source: null,
    });
    messages.value.push(cur);
  }
  scrollBottom();

  streamChat(
    {
      session_id: currentSessionId.value,
      message: text,
      role_code: selected.length === 1 ? selected[0] : null,
      consult_roles: consultRoles ?? [],
    },
    {
      onNotice(m) {
        dispatchNotice.value =
          m.reason + (m.mismatch ? "；已保留本轮指定角色" : "");
      },
      onMeta(m) {
        if (m.route.source === "consult" && cur && !cur.content) {
          messages.value = messages.value.filter((x) => x !== cur);
          cur = null;
        }
        currentSessionId.value = m.session_id;
        if (cur && m.route.source !== "consult") {
          cur.role_code = m.route.role_code;
          cur.role_name = m.route.role_name;
          cur.route_source = m.route.source;
        }
      },
      onSegment(seg) {
        if (cur) cur.streaming = false;
        cur = reactive({
          sender: "agent",
          content: "",
          streaming: true,
          role_code: seg.role_code,
          role_name: seg.summary ? `${seg.role_name} · 汇总` : seg.role_name,
          route_source: "consult",
        });
        messages.value.push(cur);
        scrollBottom();
      },
      onDelta(t) {
        if (!cur) {
          cur = reactive({
            sender: "agent",
            content: "",
            streaming: true,
            role_code: null,
            role_name: null,
            route_source: null,
          });
          messages.value.push(cur);
        }
        cur.content += t;
        scrollBottom();
      },
      onDone() {
        if (cur) cur.streaming = false;
        sending.value = false;
        consultPicked.value = [];
        refreshSessions();
      },
      onError(msg) {
        if (cur) {
          cur.streaming = false;
          cur.error = msg;
        } else {
          messages.value.push({ sender: "agent", content: "", error: msg });
        }
        sending.value = false;
      },
    },
  );
}

onMounted(loadData);
</script>

<style scoped>
.chat-page {
  height: calc(100dvh - 64px);
  min-height: 480px;
  position: relative;
  border-bottom: 1px solid var(--ui-border);
}
.sidebar {
  background: var(--ui-surface);
  border-right: 1px solid var(--ui-border);
  display: flex;
  flex-direction: column;
  padding: 24px 16px;
  min-width: 0;
}
.session-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 15px;
}
.team-name {
  font-size: 12px;
  color: var(--ui-muted);
  margin: 8px 0 24px;
  overflow-wrap: anywhere;
}
.new-btn {
  width: 100%;
  margin: 0 0 12px;
}
.session-search {
  margin-bottom: 16px;
}
.session-list {
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}
.session-item {
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 12px;
  margin-bottom: 8px;
  cursor: pointer;
}
.session-item:hover {
  background: var(--ui-bg);
}
.session-item.active {
  border-color: var(--ui-primary-border);
  background: var(--ui-primary-soft);
}
.s-title {
  font-size: 14px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.s-meta {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 12px;
  color: var(--ui-muted);
  margin-top: 8px;
}
.s-actions {
  display: flex;
  justify-content: flex-end;
}
.s-actions .el-button {
  font-size: 12px;
}
.session-item.archived .s-title {
  color: var(--ui-muted);
}
.shared-note {
  margin: 16px 0 0;
  padding-top: 16px;
  border-top: 1px solid var(--ui-border);
  font-size: 12px;
  line-height: 1.8;
  color: var(--ui-muted);
}
.main {
  padding: 0;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  background: var(--ui-surface);
}
.chat-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 24px 32px 12px;
}
.chat-heading h1 {
  font-size: 20px;
  margin: 0;
}
.chat-heading p {
  color: var(--ui-muted);
  font-size: 12px;
  margin: 4px 0;
}
.consult-toolbar {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  padding: 8px 32px 16px;
  border-bottom: 1px solid var(--ui-border);
}
.consult-hint {
  font-size: 12px;
  color: var(--ui-muted);
}
.consult-toolbar .el-button {
  margin-left: auto;
}
.persona-bar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  padding: 16px 32px;
  border-bottom: 1px solid var(--ui-border);
  background: var(--ui-bg);
  max-height: 220px;
  overflow: auto;
}
.persona-bar p {
  width: 100%;
  margin: 4px 0 0;
}
.messages :deep(.el-empty) {
  padding: 20px 12px;
  background: transparent;
}
.messages :deep(.el-empty__image) {
  width: 100px;
}
.messages {
  flex: 1;
  min-height: 100px;
  overflow-y: auto;
  padding: 28px max(24px, calc((100% - 860px) / 2));
  scrollbar-gutter: stable;
  background: var(--ui-bg);
}
.msg-row {
  display: flex;
  margin-bottom: 24px;
}
.msg-row.right {
  justify-content: flex-end;
}
.bubble {
  max-width: 92%;
  min-width: 0;
  border-radius: 8px;
  padding: 16px 20px;
  font-size: 15px;
  line-height: 1.9;
  overflow-wrap: anywhere;
}
.bubble.user {
  background: var(--ui-primary);
  color: #fff;
}
.bubble.agent {
  background: var(--ui-surface);
  border: 1px solid var(--ui-border);
}
.bubble.user :deep(a) {
  color: white;
  text-decoration: underline;
}
.route-tag {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.route-desc {
  font-size: 12px;
  color: var(--ui-muted);
}
.content :deep(p) {
  margin: 8px 0;
}
.content :deep(pre) {
  white-space: pre;
  overflow-x: auto;
  max-width: 100%;
}
.content :deep(table) {
  display: block;
  max-width: 100%;
  overflow-x: auto;
  border-collapse: collapse;
}
.content :deep(th),
.content :deep(td) {
  border: 1px solid var(--ui-border);
  padding: 8px 12px;
}
.content :deep(code) {
  font-size: 13px;
}
.typing {
  color: var(--ui-muted);
}
.err {
  color: var(--ui-danger);
  margin-top: 12px;
  font-size: 13px;
}
.input-bar {
  padding: 20px max(24px, calc((100% - 860px) / 2)) 16px;
  border-top: 1px solid var(--ui-border);
  background: var(--ui-surface);
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
}
.input-bar > .el-textarea {
  flex: 1;
  min-width: 120px;
}
.input-bar .field-label {
  width: 100%;
  font-size: 13px;
  font-weight: 500;
}
.input-hint {
  width: 100%;
  font-size: 12px;
  color: var(--ui-muted);
  margin: 0;
}
.consult-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  width: 100%;
}
.session-backdrop,
.close-sessions,
.open-sessions {
  display: none;
}
.msg-skeleton {
  padding: 16px;
}
@media (max-width: 1400px) {
  .chat-heading {
    padding: 20px 24px 8px;
  }
  .consult-toolbar {
    padding: 8px 24px 12px;
  }
  .sidebar {
    width: 220px !important;
  }
  .persona-bar {
    padding: 16px 24px;
  }
}
@media (max-width: 900px) {
  .sidebar {
    position: absolute;
    inset: 0 auto 0 0;
    z-index: 20;
    width: min(320px, 88vw) !important;
    transform: translateX(-110%);
    visibility: hidden;
    pointer-events: none;
    transition: transform 0.15s;
  }
  .sessions-open .sidebar {
    transform: translateX(0);
    visibility: visible;
    pointer-events: auto;
  }
  .open-sessions,
  .close-sessions {
    display: inline-flex;
  }
  .sessions-open .session-backdrop {
    display: block;
    position: absolute;
    inset: 0;
    background: #0f172a60;
    z-index: 19;
    border: 0;
    padding: 0;
  }
  .chat-page {
    overflow: hidden;
  }
  .messages {
    padding: 24px 16px;
  }
  .input-bar {
    padding: 16px;
  }
  .chat-heading {
    padding: 16px;
  }
  .consult-toolbar {
    padding: 8px 16px 12px;
  }
  .persona-bar {
    padding: 12px 16px;
  }
  .bubble {
    padding: 12px 16px;
    max-width: 100%;
  }
  .consult-toolbar .el-button {
    margin-left: 0;
  }
  .input-hint {
    font-size: 11px;
  }
}
@media (max-width: 767px) {
  .chat-page {
    height: calc(100dvh - 60px);
  }
  .chat-heading h1 {
    font-size: 18px;
  }
  .consult-toolbar .consult-hint {
    display: none;
  }
  .input-bar {
    gap: 8px;
  }
  .input-bar .field-label {
    display: none;
  }
  .messages {
    padding: 20px 12px;
  }
  .bubble {
    font-size: 15px;
  }
}
</style>
