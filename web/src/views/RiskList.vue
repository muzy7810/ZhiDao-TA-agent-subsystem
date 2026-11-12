<template>
  <section class="view view-risklist risk-list">
    <PageHeader
      title="风险跟进"
      description="结合源码、任务与工期核实风险。无快照的组不会被自动判为落后。"
    />
    <div class="toolbar" aria-label="风险筛选与操作">
      <el-select
        v-model="status"
        aria-label="风险状态"
        placeholder="全部状态"
        clearable
        ><el-option label="待跟进" value="open" /><el-option
          label="已解决"
          value="resolved" /><el-option
          label="已忽略"
          value="ignored" /></el-select
      ><el-select
        v-model="teamId"
        aria-label="筛选课题组"
        placeholder="全部课题组"
        clearable
        ><el-option
          v-for="t in teams"
          :key="t.id"
          :label="t.team_no + ' · ' + t.name"
          :value="t.id" /></el-select
      ><el-button @click="search">查询</el-button
      ><el-button :loading="scanning" @click="scan">扫描风险</el-button
      ><el-button type="primary" @click="composer.open(teams)"
        >发送提醒</el-button
      ><router-link to="/admin/notifications">查看已发送提醒 →</router-link>
    </div>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <el-empty
      v-if="!loading && !items.length"
      description="当前筛选下暂无风险；无快照的组不会被判为落后"
    />
    <el-card
      v-for="r in items"
      :key="r.id"
      v-loading="loading"
      shadow="never"
      class="card"
      ><h3>
        {{ r.team_no }} · {{ r.team_name }}
        <el-tag :type="r.level === 'high' ? 'danger' : 'warning'">{{
          labels[r.risk_type] || r.risk_type
        }}</el-tag>
      </h3>
      <p>{{ r.description }}</p>
      <p>建议：{{ r.suggestion }}</p>
      <p>{{ formatTime(r.detected_at) }} · {{ statuses[r.status] }}</p>
      <div class="toolbar">
        <router-link :to="'/admin/teams/' + r.team_id">查看快照依据</router-link
        ><el-button
          :disabled="busy || r.status !== 'open'"
          @click="handle(r, 'resolved')"
          >标记已解决</el-button
        ><el-button
          :disabled="busy || r.status !== 'open'"
          @click="handle(r, 'ignored')"
          >忽略</el-button
        ><el-button @click="composer.open(teams, r.team_id)"
          >发送提醒</el-button
        >
      </div></el-card
    >
    <el-pagination
      v-model:current-page="page"
      :total="total"
      :page-size="20"
      layout="prev,pager,next,total"
      @current-change="load"
    />
    <NotificationComposer ref="composer" />
  </section>
</template>
<script setup>
import { formatTime } from "../utils/time";
import { onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { ElMessage } from "element-plus";
import { http, detail } from "../api";
import NotificationComposer from "../components/NotificationComposer.vue";
const route = useRoute();
const items = ref([]),
  teams = ref([]),
  status = ref("open"),
  teamId = ref(null),
  page = ref(1),
  total = ref(0),
  loading = ref(false),
  busy = ref(false),
  scanning = ref(false),
  error = ref(""),
  composer = ref(null);
const labels = {
    progress_lag: "估计进度较低",
    no_activity: "源码活动待核实",
    test_missing: "测试证据待补齐",
  },
  statuses = { open: "待跟进", resolved: "已解决", ignored: "已忽略" };
function queryTeamId() {
  const value = Number(route.query.team_id);
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}
function applyQuery({ openComposer = false } = {}) {
  const requestedTeam = queryTeamId();
  if (requestedTeam) teamId.value = requestedTeam;
  if (openComposer && route.query.compose === "1" && requestedTeam && composer.value)
    composer.value.open(teams.value, requestedTeam);
}
async function load() {
  loading.value = true;
  error.value = "";
  try {
    const { data } = await http.get("/risks", {
      params: {
        page: page.value,
        status: status.value || undefined,
        team_id: teamId.value || undefined,
      },
    });
    items.value = data.items;
    total.value = data.total;
  } catch (e) {
    error.value = detail(e, "风险加载失败");
  } finally {
    loading.value = false;
  }
}
function search() {
  page.value = 1;
  load();
}
async function scan() {
  scanning.value = true;
  try {
    const { data } = await http.post("/risks/scan", null, {
      params: { team_id: teamId.value || undefined },
    });
    ElMessage.success(
      "新增" + data.created + "条，已有风险" + data.skipped + "条",
    );
    await load();
  } catch (e) {
    error.value = detail(e, "扫描失败");
  } finally {
    scanning.value = false;
  }
}
async function handle(row, value) {
  busy.value = true;
  try {
    await http.patch("/risks/" + row.id, { status: value });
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
  } catch (e) {
    error.value = detail(e, "课题组加载失败");
  }
  applyQuery();
  await load();
  applyQuery({ openComposer: true });
});
watch(
  () => route.query,
  () => {
    applyQuery({ openComposer: true });
    search();
  },
);
</script>
