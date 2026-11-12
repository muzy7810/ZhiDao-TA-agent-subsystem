<template>
  <section v-loading="loading" class="view view-teaching-detail">
    <PageHeader
      :title="data ? data.team_no + ' · ' + data.name : '课题组详情'"
      description="查看该组任务书、规划与快照；项目基线和任务由学生维护。"
      ><template #actions
        ><RouterLink class="el-button" :to="homeFor(auth.user?.role)"
          >返回课题组列表</RouterLink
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
          description="尚无进度快照，请在跟进时引导该组上传源码并评估"
        />
        <template v-else>
          <el-select
            v-model="selected"
            aria-label="选择快照"
            style="width: min(100%, 440px)"
            ><el-option
              v-for="s in data.history"
              :key="s.id"
              :value="s.id"
              :label="`${time(s.snapshot_at)} · ${s.progress_pct == null ? &quot;待核对&quot; : s.progress_pct + &quot;%&quot;} · ${s.stage}`"
          /></el-select>
          <el-alert
            v-if="isEvidenceMismatch"
            class="review-callout"
            type="warning"
            :closable="false"
            show-icon
            title="本次源码与任务书可能不匹配，暂不显示进度估计"
            description="请先核对项目范围、源码来源和任务书版本；确认后再安排学生补充正确证据。此状态不能作为成绩或完成度判断。"
          />
          <SnapshotView :snapshot="snapshot" />
          <div v-if="isEvidenceMismatch" class="review-actions">
            <RouterLink class="el-button" :to="riskLink">查看该组风险</RouterLink>
            <RouterLink class="el-button el-button--primary" :to="remindLink">向该组发送核对提醒</RouterLink>
          </div>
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
import { computed, onMounted, ref } from "vue";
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
const isEvidenceMismatch = computed(
  () => snapshot.value?.metrics?.evidence_alignment === "mismatch",
);
const riskLink = computed(() => ({ path: "/admin/risks", query: { team_id: route.params.teamId } }));
const remindLink = computed(() => ({ path: "/admin/risks", query: { team_id: route.params.teamId, compose: "1" } }));
const status = {
  todo: "待开始",
  doing: "进行中",
  done: "已完成（自报）",
  blocked: "受阻",
};
const time = formatTime;
async function load() {
  loading.value = true;
  error.value = "";
  try {
    data.value = (
      await http.get("/dashboard/teams/" + route.params.teamId)
    ).data;
    selected.value = data.value.history[0]?.id;
  } catch (e) {
    data.value = null;
    error.value = detail(e, "教学资料加载失败");
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>
<style scoped>
.review-callout { margin: 16px 0; }
.review-actions { display: flex; flex-wrap: wrap; gap: 12px; margin: 20px 0; }
</style>
