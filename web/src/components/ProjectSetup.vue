<template>
  <el-card class="project-setup" shadow="never"
    ><template #header
      >项目工期 <span class="hint">组长维护，组内共享</span></template
    >
    <el-form label-position="top" :disabled="!isLeader || saving"
      ><div class="fields">
        <el-form-item label="开始日期"
          ><el-date-picker
            v-model="start"
            type="date"
            value-format="YYYY-MM-DD" /></el-form-item
        ><el-form-item label="总工期（自然日）"
          ><el-input-number v-model="days" :min="1" :max="3650" :precision="0"
        /></el-form-item>
      </div>
      <el-button
        v-if="isLeader"
        type="primary"
        :disabled="!start"
        :loading="saving"
        @click="save"
        >保存工期</el-button
      ></el-form
    >
    <p class="hint">
      {{ summary }}
      修改工期不会改写旧快照，请在进度页重新评估。任务书在下方统一维护。
    </p>
  </el-card>
</template>
<script setup>
import { ref, watch } from "vue";
import { ElMessage } from "element-plus";
import { detail } from "../api";
import { getProgress } from "../api/progress";
import { saveSchedule } from "../api/project";
const props = defineProps({ teamId: Number, isLeader: Boolean }),
  emit = defineEmits(["saved"]);
const start = ref(""),
  days = ref(28),
  saving = ref(false),
  summary = ref("");
watch(
  () => props.teamId,
  async (id) => {
    if (!id) return;
    try {
      const { data } = await getProgress(id, 1);
      start.value = data.schedule.start_date || "";
      days.value = data.schedule.total_days || 28;
      summary.value = data.schedule.configured
        ? "当前截止日期：" + data.schedule.end_date + "。"
        : "当前尚未设置工期。";
    } catch (e) {
      ElMessage.error(detail(e, "工期加载失败"));
    }
  },
  { immediate: true },
);
async function save() {
  saving.value = true;
  try {
    const { data } = await saveSchedule(props.teamId, {
      start_date: start.value,
      total_days: days.value,
    });
    summary.value = "当前截止日期：" + data.end_date + "。";
    ElMessage.success("工期已保存");
    emit("saved");
  } catch (e) {
    ElMessage.error(detail(e, "工期保存失败"));
  } finally {
    saving.value = false;
  }
}
</script>
