<template>
  <section class="view view-notifications notifications">
    <PageHeader
      :title="student ? '站内提醒' : '已发送提醒'"
      :description="student ? '查看教师和助教对项目的提醒。已读只记录你看过这条消息。'
        : '查看哪些组已收到提醒，以及截至当前的已读人数。已读不代表任务完成。'"
    >
      <template v-if="!student" #actions>
        <RouterLink class="el-button" :to="riskLink">返回风险跟进</RouterLink>
      </template>
    </PageHeader>
    <div class="toolbar">
      <el-checkbox v-if="student" v-model="unreadOnly" :disabled="loading || busy" @change="search">仅看未读</el-checkbox>
      <RouterLink v-else-if="teamId || receiptId" to="/admin/notifications">查看全部发送记录</RouterLink>
      <el-button :loading="loading" :disabled="busy" @click="load">刷新</el-button>
    </div>
    <p v-if="message" class="guide" role="status">{{ message }}</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-loading="loading" :aria-busy="loading">
      <el-empty
        v-if="!loading && !error && !items.length"
        :description="emptyMessage"
      >
        <RouterLink v-if="!student && !receiptId" :to="riskLink">去风险跟进</RouterLink>
      </el-empty>
      <el-card v-for="n in items" :key="n.id" shadow="never" class="card notification-card">
        <div class="notification-heading">
          <h3>{{ n.title }}</h3>
          <el-tag v-if="student" :type="n.read_at ? 'info' : 'warning'">{{ n.read_at ? "已读" : "未读" }}</el-tag>
        </div>
        <p class="guide">
          {{ n.sender_name || "教学人员" }} · {{ formatTime(n.created_at) }}
          · {{ n.team_name ? n.team_no + " · " + n.team_name : "原课题组" }}
        </p>
        <p class="content">{{ n.content }}</p>
        <p v-if="!student" class="delivery">
          发送时 {{ n.recipients }} 位收件人 · 当前 {{ n.read_count ?? 0 }} / {{ n.recipients }} 位已读
        </p>
        <div class="toolbar">
          <RouterLink v-if="student && n.current_team" to="/team">查看本组项目</RouterLink>
          <RouterLink v-else-if="!student" :to="{ path: '/admin/teams/' + n.team_id }">查看该组资料</RouterLink>
          <el-button v-if="student && !n.read_at" :disabled="busy || loading" @click="read(n)">标记已读</el-button>
        </div>
      </el-card>
    </div>
    <el-pagination
      v-if="total > 20"
      v-model:current-page="page"
      :total="total"
      :page-size="20"
      layout="prev,pager,next,total"
      @current-change="load"
    />
  </section>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { http, detail } from "../api";
import { useAuthStore } from "../stores/auth";

const route = useRoute(), auth = useAuthStore();
const student = computed(() => auth.user?.role === "student");
const items = ref([]), page = ref(1), total = ref(0), unreadOnly = ref(false);
const loading = ref(false), busy = ref(false), error = ref(""), message = ref("");
function queryId(raw) {
  if (typeof raw !== "string" || !/^[1-9]\d*$/.test(raw)) return null;
  const id = Number(raw);
  return Number.isSafeInteger(id) ? id : null;
}
const teamId = computed(() => student.value ? null : queryId(route.query.team_id));
const receiptId = computed(() => student.value ? null : queryId(route.query.notification_id));
const riskLink = computed(() => ({ path: "/admin/risks", query: teamId.value ? { team_id: teamId.value } : {} }));
const emptyMessage = computed(() => student.value
  ? unreadOnly.value ? "没有未读提醒，可取消筛选查看历史。" : "暂无提醒。收到教师或助教的通知后会显示在这里。"
  : receiptId.value ? "未找到这条发送记录，或它已不在你的指导范围。" : "当前范围内暂无已发送提醒。");

let request = 0;
async function load() {
  const id = ++request;
  loading.value = true;
  error.value = "";
  try {
    const { data } = await http.get("/notifications", {
      params: {
        page: page.value, unread_only: unreadOnly.value,
        team_id: teamId.value || undefined, notification_id: receiptId.value || undefined,
      },
    });
    if (id !== request) return;
    items.value = data.items;
    total.value = data.total;
  } catch (e) {
    if (id !== request) return;
    items.value = [];
    total.value = 0;
    error.value = detail(e, "提醒加载失败，请刷新重试");
  } finally {
    if (id === request) loading.value = false;
  }
}
function search() {
  page.value = 1;
  message.value = "";
  load();
}
async function read(n) {
  if (busy.value || loading.value) return;
  busy.value = true;
  error.value = "";
  message.value = "";
  try {
    const { data } = await http.patch("/notifications/" + n.id + "/read");
    items.value = items.value.map((item) => item.id === n.id ? { ...item, read_at: data.read_at } : item);
    window.dispatchEvent(new Event("notifications-changed"));
    if (unreadOnly.value) {
      items.value = items.value.filter((item) => item.id !== n.id);
      total.value = Math.max(0, total.value - 1);
      page.value = Math.min(page.value, Math.max(1, Math.ceil(total.value / 20)));
      await load();
    }
    message.value = "已标记为已读。";
  } catch (e) {
    error.value = detail(e, "更新已读失败，请重试");
  } finally {
    busy.value = false;
  }
}
watch(() => [student.value, teamId.value, receiptId.value], search, { immediate: true });
</script>

<style scoped>
.notification-heading { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.notification-heading h3 { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.notification-card .content { white-space: pre-wrap; overflow-wrap: anywhere; }
.delivery { color: var(--ui-secondary); }
</style>
