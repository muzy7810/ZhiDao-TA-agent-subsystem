<template>
  <div class="view view-adminstats">
    <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" />
    <PageHeader
      title="服务与用量"
      description="查看助教服务、例行检查和近期使用情况。"
    />
    <el-card shadow="never" style="margin: 24px 0"
      ><template #header>模型服务</template>
      <p><strong>{{ model?.model || "AI 助教" }}</strong> · {{ model == null ? "状态未知" : model.configured ? "可检查连接" : "尚不可用" }}</p>
      <el-button :loading="testing" @click="probe">检查连接</el-button>
      <p class="scope">
        连接检查不会读取学生会话。
      </p></el-card
    >

    <el-card shadow="never" style="margin: 24px 0"
      ><template #header>每日快照与风险扫描</template>
      <p>
        {{
          schedule == null ? "状态未知" : schedule.running
            ? "正在运行"
            : schedule?.enabled
              ? "已启用，暂未运行"
              : "已关闭"
        }}
        · 北京时间每日 {{ schedule?.hour ?? "—" }}:00
      </p>
      <p>
        下次执行：{{
          schedule?.next_run_at ? formatTime(schedule.next_run_at) : "暂无"
        }}
      </p>
      <p>
        最近结果：{{
          schedule?.last_run ? "已记录最近一次执行结果" : "尚无运行记录"
        }}
      </p>
      <details v-if="schedule?.last_run">
        <summary>查看最近执行详情</summary>
        <dl class="schedule-summary">
          <div><dt>执行时间</dt><dd>{{ formatTime(schedule.last_run.at) }}</dd></div>
          <div v-for="[key, label] in scheduleFields" :key="key"><dt>{{ label }}</dt><dd>{{ schedule.last_run.result?.[key] ?? "—" }}</dd></div>
        </dl>
      </details></el-card
    >
    <el-row :gutter="14">
      <el-col :xs="12" :md="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-num">{{ stats.llm_total?.calls ?? "-" }}</div>
          <div class="stat-label">AI 调用（累计）</div>
        </el-card>
      </el-col>
      <el-col :xs="12" :md="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-num">
            {{ fmtTokens(stats.llm_total?.tokens_total) }}
          </div>
          <div class="stat-label">处理量（累计）</div>
        </el-card>
      </el-col>
      <el-col :xs="12" :md="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-num">{{ stats.users?.total ?? "-" }}</div>
          <div class="stat-label">用户总数</div>
        </el-card>
      </el-col>
      <el-col :xs="12" :md="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat-num">{{ storageRow("chat_message") }}</div>
          <div class="stat-label">消息条数</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" style="margin-top: 14px">
      <template #header>近 14 天的 AI 用量</template>
      <el-table :data="stats.llm_daily || []" size="small" v-loading="loading">
        <el-table-column prop="date" label="日期" width="120" />
        <el-table-column label="调用量" min-width="260">
          <template #default="{ row }">
            <div class="bar-wrap">
              <div
                class="bar calls"
                :style="{ width: barPct(row.calls, maxCalls) }"
              ></div>
              <span class="bar-num">{{ row.calls }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="处理量（输入 / 输出）" min-width="240">
          <template #default="{ row }">
            <div class="bar-wrap">
              <div
                class="bar tokens"
                :style="{
                  width: barPct(row.tokens_in + row.tokens_out, maxTokens),
                }"
              ></div>
              <span class="bar-num"
                >{{ fmtTokens(row.tokens_in) }} /
                {{ fmtTokens(row.tokens_out) }}</span
              >
            </div>
          </template>
        </el-table-column>
      </el-table>
      <el-empty
        v-if="!loading && !(stats.llm_daily || []).length"
        description="暂无 AI 调用记录"
        :image-size="60"
      />
    </el-card>

    <el-row :gutter="14" style="margin-top: 14px">
      <el-col :xs="24" :md="10">
        <el-card shadow="never">
          <template #header>用户规模（按角色）</template>
          <div class="role-row">
            <el-tag
              v-for="(count, role) in stats.users?.by_role || {}"
              :key="role"
              size="large"
              effect="plain"
              class="role-tag"
            >
              {{ roleLabel(role) }} × {{ count }}
            </el-tag>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="14">
        <el-card shadow="never">
          <template #header>平台活动记录</template>
          <div class="storage-grid">
            <div
              v-for="s in activityRows"
              :key="s.table"
              class="storage-item"
            >
              <span class="storage-rows">{{ s.rows }}</span>
              <span class="storage-table">{{ activityLabels[s.table] }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { ElMessage } from "element-plus";
import { computed, onMounted, ref } from "vue";
import { http, detail } from "../api";
import { getAdminStats } from "../api/admin";

const schedule = ref(null);
const stats = ref({}),
  model = ref(null),
  testing = ref(false);
async function probe() {
  testing.value = true;
  try {
    await http.post("/admin/model/test");
    ElMessage.success("AI 助教已成功响应。");
  } catch (e) {
    ElMessage.error(detail(e, "连接测试失败"));
  } finally {
    testing.value = false;
  }
}
const loading = ref(false);

const ROLE_LABEL = {
  student: "学生",
  ta: "助教",
  teacher: "教师",
  admin: "管理员",
};
const scheduleFields = [["created", "生成评估"], ["risk_created", "新增风险"], ["skipped", "已跳过"], ["failed", "失败"]];
const activityLabels = { team: "课题组", chat_session: "问答会话", task_book: "任务书版本", plan_task: "规划任务", progress_snapshot: "进度评估", source_archive: "源码提交", common_question: "常见问题", risk_record: "风险线索", notification: "项目提醒", operation_log: "操作记录" };
const activityRows = computed(() => (stats.value.storage || []).filter((row) => Object.hasOwn(activityLabels, row.table)));
const roleLabel = (r) => ROLE_LABEL[r] || r;

const maxCalls = computed(() =>
  Math.max(1, ...(stats.value.llm_daily || []).map((d) => d.calls)),
);
const maxTokens = computed(() =>
  Math.max(
    1,
    ...(stats.value.llm_daily || []).map((d) => d.tokens_in + d.tokens_out),
  ),
);
const barPct = (v, max) =>
  `${Math.max(2, Math.round(((v || 0) / max) * 100))}%`;
const fmtTokens = (n) =>
  n == null ? "-" : n >= 10000 ? `${(n / 10000).toFixed(1)} 万` : String(n);
const storageRow = (t) =>
  (stats.value.storage || []).find((s) => s.table === t)?.rows ?? "-";

const loadError = ref("");
onMounted(async () => {
  loading.value = true;
  try {
    const { data } = await getAdminStats();
    stats.value = data;
    model.value = (await http.get("/admin/model")).data;
    schedule.value = (await http.get("/admin/scheduler")).data;
  } catch (e) {
    loadError.value = detail(e, "部分服务或用量信息暂时无法读取。请稍后刷新页面。");
  } finally {
    loading.value = false;
  }
});
</script>

<style scoped>
.schedule-summary { display: flex; gap: 12px 24px; flex-wrap: wrap; }
.schedule-summary dd { margin: 0; font-weight: 600; }
.schedule-summary dt { color: var(--ui-secondary); }
</style>
