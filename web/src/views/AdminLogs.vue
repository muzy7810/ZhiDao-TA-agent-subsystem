<template>
  <section class="view view-adminlogs">
    <PageHeader
      title="操作记录"
      description="按操作类型和操作人追溯账号、编组等变更；记录只读。"
    />
    <div class="toolbar">
      <el-select
        v-model="action"
        aria-label="操作类型"
        placeholder="选择操作类型"
        clearable
      >
        <el-option v-for="(label, key) in labels" :key="key" :label="label" :value="key" />
      </el-select><el-input-number
        v-model="userId"
        :precision="0"
        :controls="false"
        placeholder="操作人ID"
        aria-label="操作人ID"
      /><el-button @click="search">查询</el-button>
    </div>
    <el-alert
      v-if="error"
      :title="error"
      type="error"
      :closable="false"
    /><el-table :data="items" v-loading="loading" empty-text="没有符合条件的操作记录"
      ><el-table-column label="时间（北京时间）" min-width="190"
        ><template #default="{ row }">{{
          formatTime(row.created_at)
        }}</template></el-table-column
      ><el-table-column
        prop="user_id"
        label="操作人ID"
        width="110" /><el-table-column
        label="操作类型" min-width="132"
        ><template #default="{ row }">{{ labels[row.action] || "其他操作" }}</template></el-table-column /><el-table-column
        label="对象" min-width="120"
        ><template #default="{ row }">{{ targetLabel(row.target) }}</template></el-table-column /></el-table
    ><el-pagination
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
import { onMounted, ref } from "vue";
import { http, detail } from "../api";
const labels = {
  account_create: "创建账号", account_import: "导入账号", account_update: "编辑账号",
  account_reset_password: "重置密码", password_change: "修改密码", team_import: "导入编组",
  notification_send: "发送提醒", risk_handle: "处理风险", task_request_review: "审批任务",
  task_bulk_update: "批量更新任务", task_bulk_delete: "批量删除任务", scheduled_run: "例行检查",
  login: "账号登录", demo_login: "演示账号登录",
};
const targetLabel = (value) => {
  if (!value) return "—";
  const [kind, id] = value.split(":");
  const name = { user: "账号", users: "账号", team: "课题组", notification: "提醒", risk: "风险", daily_snapshot: "进度评估" }[kind];
  return name ? name + (id ? " #" + id : "") : "—";
};
const items = ref([]),
  loading = ref(false),
  page = ref(1),
  total = ref(0),
  action = ref(""),
  userId = ref(null),
  error = ref("");
async function load() {
  loading.value = true;
  error.value = "";
  try {
    const { data } = await http.get("/admin/logs", {
      params: {
        page: page.value,
        action: action.value,
        user_id: userId.value || undefined,
      },
    });
    items.value = data.items;
    total.value = data.total;
  } catch (e) {
    error.value = detail(e, "审计记录加载失败");
  } finally {
    loading.value = false;
  }
}
function search() {
  page.value = 1;
  load();
}
onMounted(load);
</script>
