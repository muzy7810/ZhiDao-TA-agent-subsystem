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
          <h1>项目助教</h1>
          <p>
            {{
              team
                ? team.team_no + " · " + team.name
                : "讨论项目中的问题，找出下一步行动"
            }}
          </p>
        </div>
        <el-button class="open-sessions" @click="sessionPanel = true"
          >会话历史</el-button
        >
      </div>
      <!-- 角色选择为可选项，默认无需设置。 -->
      <div class="consult-toolbar">
        <el-tag effect="plain">{{
          consultPicked.length > 1
            ? "多角度建议"
            : consultPicked.length
              ? "指定角色"
              : "自动回答"
        }}</el-tag
        ><span class="consult-hint">{{
          consultPicked.length
            ? "已选 " + consultPicked.length + " / 4 个角色"
            : "直接提问即可"
        }}</span
        ><el-button
          text
          :disabled="sending"
          :aria-label="rolesExpanded ? '收起角色' : '选择专业角色'"
          :aria-expanded="rolesExpanded"
          aria-controls="role-choices"
          @click="rolesExpanded = !rolesExpanded"
          >{{ rolesExpanded ? "收起角色" : "高级设置" }}</el-button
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
          最多选 4 个。选择多个时会分别回答并汇总，等待时间可能更长。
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
        tabindex="0"
        @scroll.passive="trackReadingPosition"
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
        <section v-else-if="team && !messages.length" class="chat-starters" aria-label="提问示例">
          <h2>今天想推进哪一步？</h2>
          <p>可以带上你的目标、卡住的地方或已有证据。点一个示例，改成你自己的问题后再发送。</p>
          <div class="starter-actions">
            <el-button v-for="starter in visibleStarters" :key="starter.id" plain
              :disabled="!!input.trim()" @click="chooseStarter(starter)">
              {{ starter.label }}
            </el-button>
          </div>
        </section>
        <div
          v-for="(m, i) in messages"
          :key="i"
          class="msg-row"
          :class="m.sender === 'user' ? 'right' : 'left'"
        >
          <div class="bubble" :class="m.sender">
            <div v-if="m.sender === 'agent'" class="route-tag">
              <el-tag size="small" :type="forcedType(m)">{{
                m.route_source === "faq" ? "常见问题"
                  : rolesExpanded || m.route_source === "consult" ? roleLabel(m) : "AI 助教"
              }}</el-tag>
              <span v-if="rolesExpanded || m.route_source === 'consult'" class="route-desc">{{ routeDesc(m) }}</span>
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

      <button v-if="!followLatest && messages.length" class="jump-latest" type="button" @click="scrollBottom(true)">
        回到最新消息 ↓
      </button>
      <!-- 输入区 -->
      <div class="input-bar">
        <el-alert v-if="turnError" :title="turnError" type="warning"
          :closable="false" role="alert" />
        <p v-if="receiptStatus" role="status" class="input-hint">{{ receiptStatus }}</p>
        <el-button v-if="unconfirmedReceipt && !sending" :loading="checkingReceipt" @click="recoverReceipt()">
          查看上一条发送结果
        </el-button>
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
          ref="inputBox"
          id="chat-message"
          v-model="input"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 6 }"
          placeholder="例如：我们想先验证这个功能，应该检查什么？"
          :disabled="sending || msgLoading || !team"
          maxlength="4000"
          @keydown.enter.exact="onComposeEnter"
        />
        <el-button
          type="primary"
          class="send-btn"
          :loading="sending"
          :disabled="!input.trim() || msgLoading || checkingReceipt || !team"
          @click="send"
        >
          {{ retryMatches ? "恢复或重试" : consultPicked.length > 1 ? "发起会诊" : "发送" }}
        </el-button>
        <el-button v-if="sending" @click="activeTurn?.abort()">停止等待</el-button>
        <p class="input-hint">
          对话由本组共享；较长问题的原文可能进入本组助教的 FAQ 候选，请勿输入个人隐私或密钥。
          AI 不会运行或验收你的项目；建议需自己核实。Enter 发送，Shift+Enter 换行。
        </p>
      </div>
    </el-main>
  </el-container>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { ElMessage } from "element-plus";
import { Search } from "@element-plus/icons-vue";
import MarkdownIt from "markdown-it";
import hljs from "highlight.js/lib/common";
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";
import { api, detail } from "../api";
import { useAuthStore } from "../stores/auth";
import { streamChat } from "../api/chat";

const sessionPanel = ref(false),
  rolesExpanded = ref(false),
  loadError = ref("");
onUnmounted(() => {
  mounted = false;
  clearTimeout(searchTimer);
  const pending = activeTurn;
  activeTurn = null;
  pending?.abort();
});
const team = ref(null);
const personas = ref([]);
const sessions = ref([]);
const currentSessionId = ref(null);
const messages = ref([]);
const input = ref("");
const inputBox = ref(null);
const retryTurn = ref(null);
const auth = useAuthStore();
const receiptStatus = ref("");
const checkingReceipt = ref(false);
const unconfirmedReceipt = ref(null);
let mounted = true;
const route = useRoute();
const sending = ref(false);
const msgBox = ref(null);
const followLatest = ref(true);
const pageLoading = ref(false);
const msgLoading = ref(false);
const consultPicked = ref([]);
const searchKw = ref("");
const dispatchNotice = ref("");
let searchTimer = null;
let activeTurn = null;
const turnError = ref("");

const ROUTE_DESC = {
  forced: "定向咨询",
  l1: "规则路由",
  l3: "AI 路由",
  keep: "上下文延续",
  clarify: "补充问题",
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
const starters = [
  { id: "review-evidence", label: "为什么显示待核对？", question: "进度页显示「待核对」。我还没有在对话里提供任务书或源码。请告诉我先检查什么、应该提供哪种证据，以及如何确认能不能继续。" },
  { id: "planning", label: "把需求拆成任务", question: "我准备把任务书拆成团队任务。应该先明确哪些信息？请给我一个可以照着做的例子。" },
  { id: "evidence", label: "准备进度证据", question: "我想给老师提交可核对的进度证据。怎么区分已有成果、还没验证的部分和下一步？" },
  { id: "review", label: "提交前做自查", question: "我准备提交项目阶段成果。请给我三条可以实际操作的自查步骤，并说明要记录哪些结果。" },
];
const visibleStarters = computed(() => {
  const requested = starters.find((s) => s.id === route.query.topic);
  const general = starters.filter((s) => s.id !== "review-evidence");
  return requested ? [requested, ...general.filter((s) => s !== requested)] : general;
});
function chooseStarter(starter) {
  if (input.value.trim()) return;
  input.value = starter.question;
  nextTick(() => inputBox.value?.focus());
}
const activePayload = computed(() => {
  const selected = consultPicked.value.map((p) => p.role_code);
  return {
    session_id: currentSessionId.value,
    message: input.value.trim(),
    role_code: selected.length === 1 ? selected[0] : null,
    consult_roles: selected.length > 1 ? selected : [],
  };
});
const retryMatches = computed(() => retryTurn.value &&
  retryTurn.value.signature === JSON.stringify(activePayload.value));
const messageRow = (m) => ({
  sender: m.sender === "user" ? "user" : "agent",
  content: m.content,
  role_code: m.agent_role,
  role_name: m.role_name,
  route_source: m.route_source,
});
function trackReadingPosition() {
  const box = msgBox.value;
  if (box) followLatest.value = box.scrollHeight - box.scrollTop - box.clientHeight < 48;
}
function scrollBottom(force = false) {
  if (force) followLatest.value = true;
  nextTick(() => {
    if (followLatest.value && msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight;
  });
}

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
    unconfirmedReceipt.value = readStoredReceipt();
    if (unconfirmedReceipt.value) await recoverReceipt();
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
  if (sending.value || checkingReceipt.value) return;
  receiptStatus.value = "";
  sessionPanel.value = false;
  currentSessionId.value = null;
  dispatchNotice.value = "";
  consultPicked.value = [];
  messages.value = [];
  turnError.value = "";
  retryTurn.value = null;
}

async function openSession(id) {
  if (sending.value || checkingReceipt.value) return;
  receiptStatus.value = "";
  sessionPanel.value = false;
  msgLoading.value = true;
  try {
    const { data } = await api.getMessages(id);
    turnError.value = "";
    currentSessionId.value = id;
    messages.value = data.map(messageRow);
    retryTurn.value = null;
    scrollBottom(true);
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

function onComposeEnter(event) {
  if (event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  send();
}

function newRequestKey() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

function receiptStorageKey() {
  return `zhidao:chat-receipt:${auth.user?.id}:${team.value?.id}`;
}

function readStoredReceipt() {
  try { return sessionStorage.getItem(receiptStorageKey()); } catch { return null; }
}

function rememberReceipt(key) {
  unconfirmedReceipt.value = key;
  try { sessionStorage.setItem(receiptStorageKey(), key); } catch { /* use the current page only */ }
}

function clearReceipt(key) {
  if (unconfirmedReceipt.value === key) unconfirmedReceipt.value = null;
  try {
    if (readStoredReceipt() === key) sessionStorage.removeItem(receiptStorageKey());
  } catch { /* storage disabled */ }
}

async function recoverReceipt() {
  const key = unconfirmedReceipt.value;
  const matchesDraft = retryMatches.value && retryTurn.value?.key === key;
  const draft = input.value;
  if (!key || checkingReceipt.value || sending.value) return;
  checkingReceipt.value = true;
  try {
    const { data: receipt } = await api.getChatReceipt(key);
    const { data } = await api.getMessages(receipt.session_id);
    if (!mounted || unconfirmedReceipt.value !== key) return;
    currentSessionId.value = receipt.session_id;
    messages.value = data.map(messageRow);
    if (matchesDraft && input.value === draft) input.value = "";
    retryTurn.value = null;
    consultPicked.value = [];
    turnError.value = "";
    receiptStatus.value = "已找回保存的回复";
    refreshSessions();
    clearReceipt(key);
    scrollBottom(true);
  } catch (e) {
    if (!mounted) return;
    receiptStatus.value = e.response?.status === 404
      ? "还没有查到上一条回复。它可能仍在处理；请稍后再查，系统没有自动重发。"
      : "暂时无法核对上一条回复。请在连接恢复后再查。";
  } finally {
    checkingReceipt.value = false;
  }
}

async function send() {
  const text = input.value.trim();
  if (!text || sending.value || checkingReceipt.value || msgLoading.value || !team.value) return;
  const payload = activePayload.value;
  const consultRoles = payload.consult_roles;
  const signature = JSON.stringify(payload);
  const requestKey = retryMatches.value ? retryTurn.value.key : newRequestKey();
  retryTurn.value = { key: requestKey, signature };
  rememberReceipt(requestKey);
  receiptStatus.value = "";
  const controller = new AbortController();
  const base = messages.value.slice();
  const timeout = setTimeout(() => controller.abort(), 330000);
  activeTurn = controller;
  turnError.value = "";
  input.value = "";
  sending.value = true;
  messages.value.push({ sender: "user", content: text });
  // 单轮/定向：预建气泡；会诊：由 segment 事件逐段建气泡
  let cur = null;
  if (!consultRoles.length) {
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
  scrollBottom(true);

  let recoveredSessionId = null;
  await streamChat(
    { ...payload, request_key: requestKey },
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
      onDone(result) {
        if (activeTurn !== controller) return;
        if (result.replayed) {
          recoveredSessionId = result.session_id;
          return;
        }
        currentSessionId.value = result.session_id;
        clearReceipt(requestKey);
        retryTurn.value = null;
        if (cur) cur.streaming = false;
        sending.value = false;
        consultPicked.value = [];
        refreshSessions();
      },
      onError(msg) {
        if (activeTurn !== controller) return;
        messages.value = base;
        input.value = text;
        turnError.value = msg === "这次提问仍在处理，请稍后恢复或重试。"
          ? "服务端仍在处理这条问题。请稍后点「查看上一条发送结果」；如果仍未找到，再点「恢复或重试」。"
          : msg;
        sending.value = false;
        refreshSessions();
      },
    },
    { signal: controller.signal },
  );
  clearTimeout(timeout);
  if (activeTurn !== controller) return;
  if (recoveredSessionId !== null) {
    try {
      const { data } = await api.getMessages(recoveredSessionId);
      if (activeTurn !== controller) return;
      messages.value = data.map(messageRow);
      currentSessionId.value = recoveredSessionId;
      consultPicked.value = [];
      retryTurn.value = null;
      turnError.value = "";
      clearReceipt(requestKey);
      ElMessage.success("已找回保存的回复");
      scrollBottom(true);
    } catch {
      if (activeTurn !== controller) return;
      messages.value = base;
      input.value = text;
      turnError.value = "回复已保存，但暂时无法读取。请再次恢复或从会话历史打开。";
    } finally {
      if (activeTurn === controller) {
        sending.value = false;
        refreshSessions();
      }
    }
  }
  if (activeTurn === controller) activeTurn = null;
}

onMounted(loadData);
</script>

<style scoped>
.chat-page {
  height: calc(100dvh - 64px);
  @media (max-width: 1199px) { height: calc(100dvh - 120px); }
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
.chat-starters {
  max-width: 36rem;
  margin: clamp(1rem, 7vh, 4rem) auto 0;
  padding: 0 .75rem;
}
.chat-starters h2 { font-size: 1.25rem; margin: 0 0 .5rem; }
.chat-starters p { color: var(--ui-secondary); margin: 0 0 1rem; line-height: 1.6; }
.starter-actions { display: flex; flex-wrap: wrap; gap: .5rem; }
.starter-actions :deep(.el-button) { margin: 0; }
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
.jump-latest { align-self: center; margin: 4px; padding: 6px 14px; border: 1px solid var(--ui-primary-border); border-radius: 99px; color: var(--ui-primary); background: var(--ui-surface); font: inherit; cursor: pointer; }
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
    height: calc(100dvh - 114px);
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
