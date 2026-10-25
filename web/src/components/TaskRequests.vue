<template>
  <el-card shadow="never" style="margin-bottom: 16px">
    <template #header
      >{{ isLeader ? "任务变更审批" : "我的任务申请" }}
      <el-button link @click="load">刷新</el-button></template
    >
    <p v-if="!rows.length">
      {{
        isLeader
          ? "暂无待审核申请，组员提交的变更将显示在这里。"
          : "暂无任务变更申请。"
      }}
    </p>
    <el-collapse v-loading="loading">
      <el-collapse-item
        v-for="r in rows"
        :key="r.id"
        :name="r.id"
        :title="
          '#' +
          r.id +
          ' · ' +
          r.applicant +
          ' · ' +
          (r.action === 'create' ? '新增任务' : '删除任务') +
          ' · ' +
          labels[r.status]
        "
      >
        <p>
          {{ formatTime(r.created_at) }} {{ r.reason ? " · " + r.reason : "" }}
        </p>
        <template v-if="r.action === 'create'"
          ><b>{{ r.payload.task.title }}</b>
          <p>里程碑：{{ r.payload.task.milestone }}</p>
          <p>{{ r.payload.task.description }}</p></template
        >
        <ul v-else>
          <li v-for="t in r.payload.tasks" :key="t.id">
            {{ t.title }}（{{ t.milestone }}）
          </li>
        </ul>
        <template v-if="isLeader && r.status === 'pending'">
          <el-button
            type="primary"
            :disabled="busy"
            @click="review(r, 'approved')"
            >通过</el-button
          >
          <el-button :disabled="busy" @click="review(r, 'rejected')"
            >驳回</el-button
          >
        </template>
      </el-collapse-item>
    </el-collapse>
  </el-card>
</template>
<script setup>
import { formatTime } from "../utils/time";
import { ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { workflows } from "../api/workflows";
import { detail } from "../api";
defineProps({ isLeader: Boolean });
const emit = defineEmits(["changed"]);
const rows = ref([]),
  loading = ref(false),
  busy = ref(false);
const labels = { pending: "待审核", approved: "已通过", rejected: "已驳回" };
async function load() {
  loading.value = true;
  try {
    rows.value = (await workflows.requests()).data;
  } catch (e) {
    ElMessage.error(detail(e, "申请加载失败"));
  } finally {
    loading.value = false;
  }
}
async function review(r, decision) {
  let reason = "";
  try {
    if (decision === "rejected") {
      reason = (
        await ElMessageBox.prompt("请输入驳回说明", "驳回申请", {
          inputValidator: (v) => !!v?.trim() || "请填写说明",
        })
      ).value;
    } else await ElMessageBox.confirm("确认通过此任务变更申请？", "审核");
  } catch {
    return;
  }
  busy.value = true;
  try {
    await workflows.review(r.id, decision, reason);
    ElMessage.success("审核结果已保存");
    await load();
    emit("changed");
  } catch (e) {
    ElMessage.error(detail(e, "审核失败"));
  } finally {
    busy.value = false;
  }
}
defineExpose({ load });
load();
</script>
