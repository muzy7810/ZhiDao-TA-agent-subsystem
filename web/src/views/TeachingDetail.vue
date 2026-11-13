<template>
  <section v-loading="loading" class="view view-teaching-detail">
    <PageHeader
      :title="data ? data.name : '课题组详情'"
      :description="data ? data.team_no + ' · 查看项目评估、研究规划和任务书' : '查看项目评估、研究规划和任务书'"
      ><template #actions
        ><RouterLink class="el-button" :to="route.query.from === 'risks' ? riskLink : homeFor(auth.user?.role)"
          >{{ route.query.from === "risks" ? "返回该组风险" : "返回课题组列表" }}</RouterLink
        ></template
      ></PageHeader
    >
    <el-alert
      v-if="error"
      :title="error"
      type="error"
      :closable="false"
    /><el-button v-if="error" @click="load">重新加载</el-button>
    <el-tabs v-if="data" v-model="tab">
      <el-tab-pane label="进度快照" name="progress">
        <el-empty
          v-if="!data.history.length"
          description="该组尚未生成进度快照。可以提醒学生提交项目源码并生成评估。"
        >
          <RouterLink class="el-button" :to="remindLink">向该组发送提醒</RouterLink>
        </el-empty>
        <template v-else>
          <div class="snapshot-heading">
          <el-tag :type="historical ? 'info' : 'success'">{{ historical ? "历史快照" : "最新快照" }}</el-tag>
          <el-button v-if="historical" @click="selected = data.history[0].id">回到最新快照</el-button>
          <label class="snapshot-choice">
            <span>选择快照</span>
            <select v-model.number="selected">
              <option v-for="s in data.history" :key="s.id" :value="s.id">{{ snapshotLabel(s) }}</option>
            </select>
          </label>
          </div>
          <el-alert
            v-if="isEvidenceMismatch"
            class="review-callout"
            type="warning"
            :closable="false"
            show-icon
            title="本次源码与任务书可能不匹配，暂不显示进度估计"
            description="请先核对项目范围、源码来源和任务书版本；确认后再安排学生补充正确证据。此状态不能作为成绩或完成度判断。"
          />
          <div class="review-actions">
            <RouterLink class="el-button" :to="riskLink">查看该组风险</RouterLink>
            <RouterLink v-if="!historical" class="el-button el-button--primary" :to="remindLink">
              {{ isEvidenceMismatch ? "向该组发送核对提醒" : "向该组发送提醒" }}
            </RouterLink>
          </div>
          <SnapshotView :snapshot="snapshot" />
        </template>
      </el-tab-pane>
      <el-tab-pane label="研究规划" name="plan"
        ><el-empty v-if="!data.plan" description="尚未建立研究规划" /><template
          v-else
          ><p>当前规划 v{{ data.plan.version }}</p>
          <el-table :data="data.plan.tasks"
            ><el-table-column
              prop="milestone"
              label="里程碑"
              min-width="140" /><el-table-column
              prop="title"
              label="任务"
              min-width="200" /><el-table-column
              prop="role_tag"
              label="建议角色"
              width="100" /><el-table-column label="状态" width="100"
              ><template #default="{ row }">{{
                status[row.status] || row.status
              }}</template></el-table-column
            ><el-table-column
              prop="due_date"
              label="截止日期"
              width="120" /></el-table></template
      ></el-tab-pane>
      <el-tab-pane label="任务书版本" name="books"
        ><el-empty
          v-if="!data.taskbooks.length"
          description="该组尚未提交任务书" />
        <details
          v-for="(b, index) in data.taskbooks"
          :key="b.id"
          :open="index === 0"
          class="staff-taskbook"
        >
          <summary>
            v{{ b.version }} · {{ b.title
            }}<span v-if="index === 0" class="caption"> · 当前版本</span>
          </summary>
          <div class="book" v-html="md.render(b.content)" /></details
      ></el-tab-pane>
    </el-tabs>
  </section>
</template>
<script setup>
import { formatTime } from "../utils/time";
import SnapshotView from "../components/SnapshotView.vue";
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import MarkdownIt from "markdown-it";
import { http, detail } from "../api";
import { homeFor } from "../roleAccess";
import { useAuthStore } from "../stores/auth";
const route = useRoute(),
  auth = useAuthStore(),
  md = new MarkdownIt({ html: false, breaks: true });
const data = ref(null),
  loading = ref(false),
  error = ref(""),
  tab = ref("progress"),
  selected = ref(null);
const snapshot = computed(() =>
  data.value?.history.find((s) => s.id === selected.value),
);
const historical = computed(() => snapshot.value?.id !== data.value?.history[0]?.id);
const isEvidenceMismatch = computed(
  () => snapshot.value?.metrics?.evidence_alignment === "mismatch",
);
const riskLink = computed(() => ({ path: "/admin/risks", query: { team_id: route.params.teamId } }));
const remindLink = computed(() => ({
  path: "/admin/risks",
  query: { team_id: route.params.teamId, compose: "1", ...(isEvidenceMismatch.value ? { template: "review" } : !data.value?.history.length ? { template: "first" } : {}) },
}));
const status = {
  todo: "待开始",
  doing: "进行中",
  done: "已完成（自报）",
  blocked: "受阻",
};
function snapshotLabel(s) {
  const metrics = s.metrics || {};
  const source = { zip: "ZIP", git: "GitHub" }[metrics.source] || "来源未记录";
  const version = metrics.evidence?.taskbook?.version;
  const taskbook = version ? "任务书 v" + version : "任务书版本未记录";
  return [s.id === data.value.history[0]?.id ? "最新" : "历史", "#" + s.id, source, taskbook, formatTime(s.snapshot_at)].join(" · ");
}
let request = 0;
async function load() {
  const id = ++request;
  loading.value = true;
  error.value = "";
  data.value = null;
  tab.value = "progress";
  try {
    const response = await http.get("/dashboard/teams/" + route.params.teamId);
    if (id !== request) return;
    data.value = response.data;
    selected.value = data.value.history[0]?.id;
  } catch (e) {
    if (id !== request) return;
    data.value = null;
    error.value = detail(e, "教学资料加载失败");
  } finally {
    if (id === request) loading.value = false;
  }
}
watch(() => route.params.teamId, load, { immediate: true });
</script>
<style scoped>
.review-callout { margin: 16px 0; }
.snapshot-heading { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.snapshot-choice { display: grid; gap: 4px; min-width: 0; width: min(100%, 470px); font-size: 13px; }
.snapshot-choice select { width: 100%; min-height: 42px; padding: 6px 8px; border: 1px solid var(--ui-border); border-radius: 6px; background: white; color: inherit; font: inherit; }
.review-actions { display: flex; flex-wrap: wrap; gap: 12px; margin: 20px 0; }
</style>
