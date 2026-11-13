<template>
  <section class="view view-risklist risk-list">
    <PageHeader title="风险跟进" description="先核实线索和项目证据，再记录处理结果或提醒学生。">
      <template #actions>
        <RouterLink class="el-button" :to="backLink">{{ currentTeam ? "返回该组资料" : "返回教学工作台" }}</RouterLink>
      </template>
    </PageHeader>
    <div class="toolbar" aria-label="风险筛选与操作">
      <el-select
        v-model="status"
        aria-label="风险状态"
        placeholder="全部状态"
        clearable
        @change="search"
      >
        <el-option label="待跟进" value="open" />
        <el-option label="已解决" value="resolved" />
        <el-option label="已忽略" value="ignored" />
      </el-select>
      <el-select
        v-model="teamId"
        aria-label="筛选课题组"
        placeholder="全部课题组"
        clearable
        @change="changeTeam"
      >
        <el-option v-for="t in teams" :key="t.id" :label="t.team_no + ' · ' + t.name" :value="t.id" />
      </el-select>
      <el-button :loading="scanning" :disabled="loading || scopeDenied" @click="scan">扫描风险</el-button>
      <el-button type="primary" :disabled="loading || !teams.length || scopeDenied" @click="composer?.open(teams, currentTeam?.id ?? null)">
        发送提醒
      </el-button>
      <RouterLink :to="sentLink">查看已发送提醒 →</RouterLink>
    </div>
    <p v-if="currentTeam" class="guide">当前只查看 {{ currentTeam.team_no }} · {{ currentTeam.name }}。</p>
    <p v-if="receipt" class="sent-receipt" role="status">
      已给 {{ receipt.teamName }} 的 {{ receipt.recipients }} 位学生发送提醒。
      <RouterLink :to="{ path: '/admin/notifications', query: { team_id: receipt.teamId, notification_id: receipt.id } }">
        查看发送记录与已读情况 →
      </RouterLink>
    </p>
    <p v-if="outcome" class="guide" role="status">{{ outcome }}</p>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <el-button v-if="error && !scopeDenied" @click="load">重新加载</el-button>
    <div v-loading="loading" :aria-busy="loading">
      <el-empty v-if="!loading && !error && !items.length" :description="emptyMessage">
        <el-button v-if="status" @click="showAllStatuses">查看所有处理状态</el-button>
      </el-empty>
      <el-card v-for="r in items" :key="r.id" shadow="never" class="card">
        <h3>{{ r.team_name }}</h3>
        <div class="risk-meta">
          <span>{{ r.team_no }}</span>
          <el-tag :type="r.level === 'high' ? 'danger' : 'warning'">{{ r.level === "high" ? "高优先线索" : "需核实" }}</el-tag>
          <span>{{ labels[r.risk_type] || "项目风险" }} · {{ statuses[r.status] }}</span>
        </div>
        <p>{{ r.description }}</p>
        <p><strong>建议：</strong>{{ r.suggestion }}</p>
        <p class="guide">发现于 {{ formatTime(r.detected_at) }}</p>
        <div class="toolbar">
          <RouterLink :to="{ path: '/admin/teams/' + r.team_id, query: { from: 'risks' } }">查看该组进度证据</RouterLink>
          <template v-if="r.status === 'open'">
            <el-button @click="composer?.open(teams, r.team_id, templates[r.risk_type])">发送提醒</el-button>
            <el-button :disabled="busy" @click="confirmHandle(r, 'resolved')">标记已解决</el-button>
            <el-button :disabled="busy" @click="confirmHandle(r, 'ignored')">忽略线索</el-button>
          </template>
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
    <NotificationComposer ref="composer" @sent="receipt = $event" />
  </section>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessageBox } from "element-plus";
import { http, detail } from "../api";
import { homeFor } from "../roleAccess";
import { useAuthStore } from "../stores/auth";
import NotificationComposer from "../components/NotificationComposer.vue";

const route = useRoute(), router = useRouter(), auth = useAuthStore();
const items = ref([]), teams = ref([]), status = ref("open"), teamId = ref(null);
const page = ref(1), total = ref(0), loading = ref(true), busy = ref(false), scanning = ref(false);
const error = ref(""), groupError = ref(""), outcome = ref(""), composer = ref(null), receipt = ref(null);
const scopeDenied = ref(false);
const labels = { progress_lag: "估计进度较低", no_activity: "源码活动待核实", test_missing: "测试证据待补齐" };
const templates = { progress_lag: "lag", no_activity: "inactive", test_missing: "test" };
const statuses = { open: "待跟进", resolved: "已解决", ignored: "已忽略" };
const currentTeam = computed(() => teams.value.find((team) => team.id === teamId.value));
const backLink = computed(() => currentTeam.value ? "/admin/teams/" + currentTeam.value.id : homeFor(auth.user?.role));
const sentLink = computed(() => ({
  path: "/admin/notifications", query: currentTeam.value ? { team_id: currentTeam.value.id } : {},
}));
const emptyMessage = computed(() =>
  status.value === "open" ? "当前没有待跟进线索。没有进度快照的组不会被判为落后。" : "当前筛选下没有风险记录。",
);
function queryTeamId() {
  const raw = route.query.team_id;
  if (typeof raw !== "string" || !/^[1-9]\d*$/.test(raw)) return null;
  const id = Number(raw);
  return Number.isSafeInteger(id) ? id : null;
}
async function applyQuery({ compose = false } = {}) {
  const requested = queryTeamId();
  teamId.value = requested;
  page.value = 1;
  await load();
  if (compose && requested === currentTeam.value?.id && route.query.compose === "1" &&
    !loading.value && !scopeDenied.value && !error.value) {
    const template = ["review", "first"].includes(route.query.template) ? route.query.template : "lag";
    composer.value?.open(teams.value, requested, template);
  }
}
let request = 0;
async function load() {
  const id = ++request;
  loading.value = true;
  error.value = "";
  scopeDenied.value = false;
  try {
    const { data } = await http.get("/risks", {
      params: { page: page.value, status: status.value || undefined, team_id: teamId.value || undefined },
    });
    if (id !== request) return;
    items.value = data.items;
    total.value = data.total;
    if (!items.value.length && page.value > 1 && total.value > 0) {
      page.value = Math.ceil(total.value / 20);
      await load();
      return;
    }
    if (groupError.value) error.value = groupError.value;
  } catch (e) {
    if (id !== request) return;
    items.value = [];
    total.value = 0;
    scopeDenied.value = e.response?.status === 404;
    error.value = scopeDenied.value ? "无法查看指定课题组。请选择权限范围内的小组。" : detail(e, "风险加载失败");
  } finally {
    if (id === request) loading.value = false;
  }
}
function search() {
  page.value = 1;
  load();
}
function showAllStatuses() {
  status.value = "";
  search();
}
function changeTeam(value) {
  const query = value ? { team_id: String(value) } : {};
  if (queryTeamId() === (value || null) && !route.query.compose) search();
  else router.replace({ query });
}
async function scan() {
  if (scanning.value || scopeDenied.value) return;
  scanning.value = true;
  outcome.value = "";
  try {
    const { data } = await http.post("/risks/scan", null, { params: { team_id: teamId.value || undefined } });
    outcome.value = data.created ? "发现 " + data.created + " 条新的风险线索，请结合项目证据核实。" : "扫描完成，没有新的风险线索。";
    status.value = "open";
    page.value = 1;
    await load();
  } catch (e) {
    error.value = detail(e, "扫描失败，可以重试");
  } finally {
    scanning.value = false;
  }
}
async function confirmHandle(row, value) {
  if (busy.value) return;
  const resolved = value === "resolved";
  busy.value = true;
  try {
    await ElMessageBox.confirm(
      row.team_no + " · " + row.team_name + "：" +
        (resolved ? "确认已核实并解决此线索？" : "确认该线索目前不适用？处理后会移出待跟进列表。"),
      resolved ? "记录解决结果" : "忽略风险线索",
      { confirmButtonText: resolved ? "确认解决" : "确认忽略", cancelButtonText: "返回核对", type: "warning" },
    );
  } catch {
    busy.value = false;
    return;
  }
  outcome.value = "";
  try {
    await http.patch("/risks/" + row.id, { status: value });
    outcome.value = "已将 " + row.team_no + " 的线索标记为" + statuses[value] + "。可按该状态筛选查看。";
    await load();
  } catch (e) {
    error.value = detail(e, "处置失败，请刷新后重试");
  } finally {
    busy.value = false;
  }
}
onMounted(async () => {
  try {
    teams.value = (await http.get("/teams")).data;
  } catch {
    groupError.value = "未能加载课题组，暂不能发送提醒。请刷新页面重试。";
  }
  await applyQuery({ compose: true });
});
watch(() => [route.query.team_id, route.query.compose, route.query.template], () => applyQuery({ compose: true }));
</script>

<style scoped>
.risk-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.sent-receipt { background: var(--ui-surface-soft, #f0f7ff); border: 1px solid var(--ui-border); border-radius: 8px; padding: 12px; }
</style>
