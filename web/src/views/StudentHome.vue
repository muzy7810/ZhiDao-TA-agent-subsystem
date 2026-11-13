<template>
  <section class="view student-home">
    <PageHeader title="项目首页" description="查看项目进展和本组下一步。" />
    <p v-if="loading" class="home-card" role="status">正在读取本组项目…</p>
    <div v-else-if="error" class="home-card">
      <el-alert type="error" :title="error" :closable="false" show-icon />
      <el-button @click="load">重新加载</el-button>
    </div>
    <section v-else-if="!team" class="home-card">
      <h2>还没有分到课题组</h2>
      <p>请联系课程教师并提供你的学号。教师完成编组后，回到这里重新查看。</p>
      <el-button type="primary" @click="load">查看是否已分组</el-button>
      <RouterLink class="other-action" to="/notifications">查看已收到的提醒</RouterLink>
    </section>
    <template v-else>
      <section class="home-card next-step">
        <span class="next-label">下一步</span>
        <p class="eyebrow">{{ team.name }} · {{ team.is_leader ? "组长" : "组员" }}</p>
        <h2>{{ next[0] }}</h2>
        <p>{{ next[1] }}</p>
        <RouterLink :to="next[2]" class="el-button el-button--primary">{{ next[3] }}</RouterLink>
      </section>
      <section class="home-card">
        <h2>项目进度一览</h2>
        <ol class="stages">
          <li><RouterLink to="/team">1. 任务书</RouterLink><span>{{ book ? "当前 v" + book.version : "待录入" }}</span></li>
          <li><RouterLink to="/plan">2. 规划与任务</RouterLink><span>{{ plan ? (outdated ? "依据待核对" : done + "/" + plan.tasks.length + " 项已完成") : "待生成" }}</span></li>
          <li><RouterLink to="/progress">3. 提交成果</RouterLink><span>{{ evidenceSummary }}</span></li>
        </ol>
      </section>
      <div class="home-links">
        <RouterLink to="/notifications">站内提醒<span v-if="unread">（{{ unread }} 条未读）</span></RouterLink>
        <RouterLink :to="{ path: '/chat', query: { topic: plan ? 'review' : 'planning' } }">向智导提问</RouterLink>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, inject, onMounted, ref } from "vue";
import { api, detail } from "../api";
import { formatTime } from "../utils/time";
import { getProgress } from "../api/progress";
import { workflows } from "../api/workflows";

const loading = ref(true), error = ref(""), team = ref(null), book = ref(null), plan = ref(null), requests = ref([]), snapshot = ref(null), evidenceState = ref("loading");
const unread = inject("workspaceUnread", ref(0));
const pending = computed(() => requests.value.filter((row) => row.status === "pending").length);
const done = computed(() => plan.value?.tasks.filter((task) => task.status === "done").length ?? 0);
const outdated = computed(() => !!(plan.value && book.value && plan.value.task_book_id !== book.value.id));
const evidenceSummary = computed(() => {
  const row = snapshot.value;
  if (evidenceState.value === "loading") return "正在读取评估记录…";
  if (evidenceState.value === "error") return "评估状态暂不可用";
  if (!row) return "尚未生成评估";
  const metrics = row.metrics || {};
  const mode = metrics.evidence_alignment === "mismatch" || metrics.assessment_mode === "rule_fallback" || row.progress_pct == null ? "证据待核对" : "已有评估";
  const source = { zip: "ZIP", git: "GitHub" }[metrics.source];
  return [mode, source, formatTime(row.snapshot_at)].filter(Boolean).join(" · ");
});
const next = computed(() => {
  const leader = team.value?.is_leader;
  if (leader && pending.value) return ["有 " + pending.value + " 项任务变更待审批", "先核对申请内容，通过后才会更新本组任务。", { path: "/plan", hash: "#task-requests" }, "查看待审批申请"];
  if (!book.value) return leader
    ? ["先录入任务书", "任务书记录本组要交付什么。录入后可以直接生成规划。", { path: "/team", query: { action: "write" } }, "去录入任务书"]
    : ["等待组长录入任务书", "任务书和规划将与全组共享。如需确认，请联系组长。", "/team", "查看课题组"];
  if (!plan.value) return leader
    ? ["用任务书生成规划", "把本组目标拆成阶段与任务，生成后请先核对。", "/plan", "去生成规划"]
    : ["等待组长生成规划", "任务书已共享。你可以先了解课程目标和交付要求。", "/team", "查看任务书"];
  if (outdated.value) return ["任务书已更新，请核对规划", leader ? "现有任务仍保留；确认范围变化后再决定是否生成新规划。" : "现有规划仍可查看；请与组长确认任务是否需要调整。", "/plan", "核对当前规划"];
  const priority = { blocked: 0, doing: 1, todo: 2 };
  const task = plan.value.tasks.filter((t) => Object.hasOwn(priority, t.status)).sort((a, b) =>
    priority[a.status] - priority[b.status] ||
    (a.due_date || "9999-12-31").localeCompare(b.due_date || "9999-12-31") || a.id - b.id
  )[0];
  if (task) return [task.status === "blocked" ? "先处理受阻任务" : "继续本组任务", task.title + (task.due_date ? " · 截止 " + task.due_date : "") + "。这是本组任务，请按实际分工更新状态。", { path: "/plan", hash: "#task-" + task.id }, "定位这项任务"];
  return ["核对成果并提交源码", "有可检查的成果时提交源码，再根据建议继续完善。任务标记不等于验收。", "/progress", "查看提交与建议"];
});
async function load() {
  loading.value = true;
  error.value = "";
  try {
    team.value = (await api.getMyTeam()).data.teams[0] || null;
    if (!team.value) return;
    const [books, planning, approvals] = await Promise.all([api.listTaskBooks(), api.getPlan(), workflows.requests()]);
    book.value = books.data.items[0] || null;
    plan.value = planning.data.current;
    requests.value = approvals.data;
    evidenceState.value = "loading";
    getProgress(team.value.id, 1).then(({ data }) => {
      snapshot.value = data.current;
      evidenceState.value = "ready";
    }).catch(() => { evidenceState.value = "error"; });
  } catch (e) {
    error.value = detail(e, "暂时无法读取项目状态，请重新加载。");
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>

<style scoped>
.student-home { display: grid; gap: 16px; align-content: start; }
.home-card { border: 1px solid var(--ui-border); border-radius: 12px; background: var(--ui-surface, white); padding: clamp(16px, 3vw, 28px); }
.next-step { border-color: var(--ui-primary-border); background: var(--ui-primary-soft); }
.next-label { display: inline-block; margin-bottom: 10px; color: var(--ui-primary); font-size: 12px; font-weight: 700; }
.home-card h2 { margin: 0 0 10px; overflow-wrap: anywhere; }
.home-card p { margin: 0 0 16px; line-height: 1.65; overflow-wrap: anywhere; }
.home-card .eyebrow { color: var(--ui-secondary); font-size: 13px; margin-bottom: 8px; }
.home-card .el-alert { margin-bottom: 12px; }
.other-action { margin-inline-start: 12px; display: inline-block; }
.stages { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.stages li { border: 1px solid var(--ui-border); border-radius: 8px; padding: 12px; display: grid; gap: 4px; }
.stages li span { color: var(--ui-secondary); font-size: 14px; }
.home-links { display: flex; gap: 16px; flex-wrap: wrap; }
@media (max-width: 600px) { .stages { grid-template-columns: 1fr; } }
</style>
