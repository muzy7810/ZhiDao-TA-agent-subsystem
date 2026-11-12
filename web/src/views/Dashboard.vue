<template>
  <section v-loading="loading" class="view view-dashboard">
    <PageHeader
      :title="isTa ? '所带组跟进' : '全局进度'"
      :description="
        isTa
          ? '优先查看需要关注的课题组，再结合任务书与快照安排指导。'
          : '掌握全班项目态势，定位需要集中指导的课题组。'
      "
      ><template #actions
        ><el-button :loading="loading" @click="load"
          >刷新进度</el-button
        ></template
      ></PageHeader
    >
    <div class="overview">
      <article>
        <span>{{ isTa ? "所带课题组" : "全班课题组" }}</span
        ><strong>{{ teams.length }}</strong>
      </article>
      <article>
        <span>需要关注</span
        ><strong>{{
          teams.filter((t) => ["red", "yellow", "review"].includes(t.health)).length
        }}</strong>
      </article>
      <article>
        <span>证据待核对</span
        ><strong>{{ teams.filter((t) => t.health === "review").length }}</strong>
      </article>
      <article>
        <span>尚未采集</span
        ><strong>{{ teams.filter((t) => t.health === "none").length }}</strong>
      </article>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-if="isTa" class="ta-work">
      <router-link to="/admin/faq-admin"
        >FAQ 候选待审 {{ stats.candidate_pending ?? "—" }} 条 →</router-link
      ><router-link to="/admin/personas">维护人设与试问 →</router-link>
    </div>
    <p class="guide">
      绿色、黄色和红色仅按最新估计值划分；“证据待核对”不代表高低进度，
      不能用于评分。灰色表示尚无快照。请结合工期、任务与实际成果判断。
    </p>
    <div class="filters">
      <el-input
        v-model="keyword"
        aria-label="查找课题组"
        placeholder="查找组号 / 课题名称"
        clearable
      /><el-select
        v-model="filter"
        placeholder="全部进度状态"
        aria-label="筛选进度状态"
        ><el-option label="全部状态" value="" /><el-option
          label="需要关注"
          value="attention" /><el-option label="证据待核对" value="review" /><el-option label="尚未采集" value="none"
      /></el-select>
    </div>
    <el-empty
      v-if="!loading && !visibleTeams.length"
      :description="
        teams.length
          ? '没有符合条件的课题组'
          : isTa
            ? '暂无所带课题组，请联系教师安排'
            : '暂无课题组，请在教学编组中导入名单'
      "
    />
    <div class="team-grid">
      <el-card v-for="t in visibleTeams" :key="t.id" shadow="never"
        ><div class="tc-head">
          <span>{{ t.team_no }}</span
          ><el-tag :type="healthType(t.health)">{{
            healthLabel(t.health)
          }}</el-tag>
        </div>
        <h3>{{ t.name }}</h3>
        <el-progress
          v-if="t.progress_pct != null"
          :percentage="t.progress_pct"
          :color="healthColor(t.health)"
        />
        <p>阶段：{{ t.stage || "未采集" }} · 成员 {{ t.member_count }} 人</p>
        <p>指导助教：{{ t.ta_name || "未指定" }}</p>
        <p>
          {{
            t.snapshot_at
              ? "最新快照：" + fmtTime(t.snapshot_at)
              : "尚未生成快照"
          }}
        </p>
        <p class="team-action" v-if="t.health === 'review'">
          先核对任务书与源码是否属于同一项目，再决定是否跟进。
        </p>
        <p class="team-action" v-else-if="t.health === 'none'">
          尚无证据快照；请引导学生先提交任务书、规划和源码。
        </p>
        <router-link :to="'/admin/teams/' + t.id"
          >{{ t.health === 'review' ? '核对证据与跟进 →' : '查看任务书、规划与进度依据 →' }}</router-link
        ></el-card
      >
    </div>
  </section>
</template>
<script setup>
import { formatTime } from "../utils/time";
import { computed, onMounted, ref } from "vue";
import { dashboardTeams, faqStats } from "../api/faq";
import { detail } from "../api";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore(),
  teams = ref([]),
  stats = ref({}),
  loading = ref(false),
  error = ref(""),
  keyword = ref(""),
  filter = ref("");
const isTa = computed(() => auth.user?.role === "ta");
const visibleTeams = computed(() =>
  teams.value.filter(
    (t) =>
      (t.team_no + " " + t.name)
        .toLowerCase()
        .includes(keyword.value.toLowerCase()) &&
      (!filter.value ||
        (filter.value === "attention"
          ? ["red", "yellow", "review"].includes(t.health)
          : t.health === filter.value)),
  ),
);
const healthType = (h) =>
  ({ green: "success", yellow: "warning", review: "warning", red: "danger", none: "info" })[h] ||
  "info";
const healthLabel = (h) =>
  ({ green: "估计较高", yellow: "需要关注", review: "证据待核对", red: "估计较低", none: "未采集" })[
    h
  ] || h;
const healthColor = (h) =>
  ({ green: "#16a34a", yellow: "#d97706", review: "#d97706", red: "#dc2626", none: "#94a3b8" })[h];
const fmtTime = formatTime;
async function load() {
  loading.value = true;
  error.value = "";
  try {
    teams.value = (await dashboardTeams()).data;
    if (isTa.value) stats.value = (await faqStats()).data;
  } catch (e) {
    error.value = detail(e, "课题组进度加载失败");
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>
