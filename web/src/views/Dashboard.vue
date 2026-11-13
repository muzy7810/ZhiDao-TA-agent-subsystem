<template>
  <section v-loading="loading" class="view view-dashboard">
    <PageHeader
      :title="isTa ? '所带组跟进' : '全局进度'"
      description="先处理已有的风险线索，再核对缺失或不匹配的项目资料。"
    >
      <template #actions>
        <RouterLink v-if="!isTa" class="el-button" to="/admin/manage">管理班级编组</RouterLink>
        <el-button :loading="loading" @click="load">刷新进度</el-button>
      </template>
    </PageHeader>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-if="!error" class="overview teaching-queues" aria-label="教学待办">
      <article>
        <strong>{{ openRisks.length }} 组</strong>
        <span>有待跟进风险线索</span>
        <RouterLink to="/admin/risks">处理风险线索 →</RouterLink>
      </article>
      <article>
        <strong>{{ evidenceReview.length }} 组</strong>
        <span>证据待核对</span>
        <button class="queue-link" type="button" @click="focusFilter('review')">查看待核对小组 →</button>
      </article>
      <article>
        <strong>{{ uncollected.length }} 组</strong>
        <span>尚无进度快照</span>
        <button class="queue-link" type="button" @click="focusFilter('none')">查看未采集小组 →</button>
      </article>
      <article v-if="isTa">
        <strong>{{ stats.candidate_pending ?? "—" }} 条</strong>
        <span>FAQ 候选待审</span>
        <RouterLink to="/admin/faq-admin">审核常见问题 →</RouterLink>
      </article>
    </div>
    <p v-if="isTa && faqError" class="guide" role="status">待审数量暂不可用，仍可打开审核页。</p>
    <p class="guide">
      风险线索需人工核实。进度估计不用于评分；证据待核对与尚未采集不代表项目落后。
    </p>
    <h2 ref="teamHeading" tabindex="-1">{{ isTa ? "所带课题组" : "全班课题组" }}（{{ teams.length }}）</h2>
    <div class="filters">
      <el-input
        v-model="keyword"
        aria-label="查找课题组"
        placeholder="查找组号 / 课题名称"
        clearable
      />
      <el-select
        v-model="filter"
        placeholder="全部状态"
        aria-label="筛选进度状态"
      >
        <el-option label="全部状态" value="" />
        <el-option label="待跟进风险" value="risk" />
        <el-option label="证据待核对" value="review" />
        <el-option label="尚未采集" value="none" />
        <el-option label="已有进度估计" value="estimated" />
      </el-select>
    </div>
    <el-empty
      v-if="!loading && !error && !visibleTeams.length"
      :description="
        teams.length
          ? '没有符合条件的课题组'
          : isTa
            ? '暂无所带课题组，请联系教师安排'
            : '暂无课题组，请先导入编组名单'
      "
    >
      <el-button v-if="teams.length" @click="clearFilters">清除筛选</el-button>
      <RouterLink v-else-if="!isTa" class="el-button el-button--primary" to="/admin/manage">去教学编组</RouterLink>
    </el-empty>
    <div class="team-grid">
      <el-card v-for="t in visibleTeams" :key="t.id" shadow="never">
        <div class="tc-head">
          <span>{{ t.team_no }}</span>
          <el-tag :type="healthType(t.health)">{{ healthLabel(t.health) }}</el-tag>
        </div>
        <h3>{{ t.name }}</h3>
        <div v-if="t.open_risk_count" class="risk-row">
          <el-tag :type="t.high_risk_count ? 'danger' : 'warning'">
            {{ t.open_risk_count }} 条待跟进风险线索<span v-if="t.high_risk_count"> · {{ t.high_risk_count }} 条高优先</span>
          </el-tag>
          <RouterLink :to="{ path: '/admin/risks', query: { team_id: t.id } }">查看该组风险</RouterLink>
        </div>
        <el-progress
          v-if="t.progress_pct != null"
          :percentage="t.progress_pct"
          :color="healthColor(t.health)"
          aria-label="静态进度估计"
        />
        <p>成员 {{ t.member_count }} 人 · 指导助教：{{ t.ta_name || "未指定" }}</p>
        <p>{{ t.snapshot_at ? "最新快照：" + fmtTime(t.snapshot_at) : "尚未生成快照" }}</p>
        <p class="team-action" v-if="t.health === 'review'">先对照任务书和源码，核对要求是否已有实现和运行证据。</p>
        <p class="team-action" v-else-if="t.health === 'none'">引导学生先完成任务书与规划，再提交源码。</p>
        <RouterLink :to="'/admin/teams/' + t.id">
          {{ t.health === 'review' ? '核对证据与跟进 →' : '查看任务书、规划与进度依据 →' }}
        </RouterLink>
      </el-card>
    </div>
  </section>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { computed, nextTick, onMounted, ref } from "vue";
import { dashboardTeams, faqStats } from "../api/faq";
import { detail } from "../api";
import { useAuthStore } from "../stores/auth";

const auth = useAuthStore();
const teams = ref([]), stats = ref({}), loading = ref(false), error = ref(""), faqError = ref(false);
const keyword = ref(""), filter = ref(""), teamHeading = ref(null);
const isTa = computed(() => auth.user?.role === "ta");
const openRisks = computed(() => teams.value.filter((t) => t.open_risk_count > 0));
const evidenceReview = computed(() => teams.value.filter((t) => t.health === "review"));
const uncollected = computed(() => teams.value.filter((t) => t.health === "none"));
const stateOrder = { review: 0, none: 1, red: 2, yellow: 3, green: 4 };
function matches(t) {
  if (filter.value === "risk") return t.open_risk_count > 0;
  if (filter.value === "estimated") return t.progress_pct != null;
  return !filter.value || t.health === filter.value;
}
const visibleTeams = computed(() => teams.value
  .filter((t) => (t.team_no + " " + t.name).toLowerCase().includes(keyword.value.trim().toLowerCase()) && matches(t))
  .sort((a, b) => (b.high_risk_count || 0) - (a.high_risk_count || 0) ||
    (b.open_risk_count || 0) - (a.open_risk_count || 0) ||
    (stateOrder[a.health] ?? 5) - (stateOrder[b.health] ?? 5) ||
    a.team_no.localeCompare(b.team_no, undefined, { numeric: true })),
);
const healthType = (h) => ({ green: "success", yellow: "warning", review: "warning", red: "info" })[h] || "info";
const healthLabel = (h) =>
  ({ green: "估计较高", yellow: "估计偏低", review: "证据待核对", red: "估计较低", none: "未采集" })[h] || h;
const healthColor = (h) => ({ green: "#16a34a", yellow: "#d97706", red: "#64748b" })[h];
const fmtTime = formatTime;
function clearFilters() {
  filter.value = "";
  keyword.value = "";
}
async function focusFilter(value) {
  keyword.value = "";
  filter.value = value;
  await nextTick();
  teamHeading.value?.focus();
}
async function load() {
  loading.value = true;
  error.value = "";
  faqError.value = false;
  const [groups, faq] = await Promise.allSettled([dashboardTeams(), isTa.value ? faqStats() : Promise.resolve(null)]);
  if (groups.status === "fulfilled") teams.value = groups.value.data;
  else {
    teams.value = [];
    error.value = detail(groups.reason, "课题组进度加载失败，请刷新重试");
  }
  stats.value = faq.status === "fulfilled" ? faq.value?.data || {} : {};
  faqError.value = faq.status === "rejected";
  loading.value = false;
}
onMounted(load);
</script>

<style scoped>
.teaching-queues article { gap: 4px; }
.teaching-queues article :is(a, button) { margin-top: 6px; }
.queue-link { text-align: left; padding: 0; border: 0; background: none; color: var(--ui-primary); cursor: pointer; font: inherit; }
.risk-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
.risk-row .el-tag { max-width: 100%; height: auto; white-space: normal; line-height: 1.4; }
</style>
