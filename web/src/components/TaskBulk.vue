<template>
  <div
    class="toolbar bulk-toolbar"
    :class="{ 'has-selection': ids.length }"
    aria-label="任务批量操作"
  >
    <el-checkbox
      :model-value="allSelected"
      :indeterminate="ids.length > 0 && !allSelected"
      @change="(v) => emit('select', v ? tasks.map((t) => t.id) : [])"
      >本版本全选</el-checkbox
    >
    <span>已选 {{ ids.length }} 项</span>
    <el-button :disabled="!ids.length || busy" @click="visible = true"
      >批量编辑</el-button
    >
    <el-button
      :disabled="!ids.length || busy"
      type="danger"
      plain
      @click="remove"
      >{{ isLeader ? "批量删除" : "批量申请删除" }}</el-button
    >
    <el-button :disabled="!ids.length" @click="emit('select', [])"
      >取消选择</el-button
    >
  </div>
  <el-dialog
    v-model="visible"
    title="批量编辑：仅修改勾选字段"
    width="min(500px, 95vw)"
  >
    <el-form label-width="110px">
      <el-form-item label="修改字段"
        ><el-checkbox-group v-model="fields"
          ><el-checkbox
            v-for="(label, key) in labels"
            :key="key"
            :value="key"
            >{{ label }}</el-checkbox
          ></el-checkbox-group
        ></el-form-item
      >
      <el-form-item v-if="fields.includes('status')" label="状态"
        ><el-select v-model="patch.status"
          ><el-option
            v-for="(label, key) in statuses"
            :key="key"
            :value="key"
            :label="label" /></el-select
      ></el-form-item>
      <el-form-item v-if="fields.includes('milestone')" label="里程碑"
        ><el-input v-model="patch.milestone" maxlength="100"
      /></el-form-item>
      <el-form-item v-if="fields.includes('role_tag')" label="负责角色"
        ><el-select v-model="patch.role_tag" clearable
          ><el-option
            v-for="(label, key) in roles"
            :key="key"
            :value="key"
            :label="label" /></el-select
      ></el-form-item>
      <el-form-item v-if="fields.includes('due_date')" label="截止日期"
        ><el-date-picker
          v-model="patch.due_date"
          value-format="YYYY-MM-DD"
          clearable
      /></el-form-item>
    </el-form>
    <p>未勾选字段保持各任务原值。角色或日期留空表示清除该字段。</p>
    <template #footer
      ><el-button @click="visible = false">取消</el-button
      ><el-button
        type="primary"
        :disabled="!fields.length"
        :loading="busy"
        @click="save"
        >确认修改 {{ ids.length }} 项</el-button
      ></template
    >
  </el-dialog>
</template>
<script setup>
import { ref, computed } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { workflows } from "../api/workflows";
import { detail } from "../api";
const props = defineProps({
  ids: Array,
  tasks: Array,
  isLeader: Boolean,
  roles: Object,
});
const emit = defineEmits(["select", "changed"]);
const visible = ref(false),
  busy = ref(false),
  fields = ref([]),
  patch = ref({
    status: "todo",
    milestone: "",
    role_tag: null,
    due_date: null,
  });
const statuses = {
  todo: "待办",
  doing: "进行中",
  done: "已完成",
  blocked: "受阻",
};
const labels = {
  status: "状态",
  milestone: "里程碑",
  role_tag: "负责角色",
  due_date: "截止日期",
};
const allSelected = computed(
  () => props.tasks.length > 0 && props.ids.length === props.tasks.length,
);
async function submit(action, data) {
  busy.value = true;
  try {
    const { data: result } = await workflows.bulk({
      task_ids: props.ids,
      revisions: Object.fromEntries(props.tasks.filter((t) => props.ids.includes(t.id)).map((t) => [t.id, t.revision])),
      action,
      ...data,
    });
    ElMessage.success(
      result.pending ? "删除申请已提交，组长审核前任务保留" : "批量操作已完成",
    );
    visible.value = false;
    emit("select", []);
    emit("changed");
  } catch (e) {
    ElMessage.error(detail(e, "批量操作失败，未确认的变更不会显示为成功"));
  } finally {
    busy.value = false;
  }
}
function save() {
  submit("edit", {
    patch: Object.fromEntries(
      fields.value.map((k) => [k, patch.value[k] || null]),
    ),
  });
}
async function remove() {
  try {
    await ElMessageBox.confirm(
      "确认对选中的 " +
        props.ids.length +
        " 项" +
        (props.isLeader ? "执行删除？" : "提交删除申请？审核前保留任务。"),
      "批量删除",
    );
  } catch {
    return;
  }
  await submit("delete", {});
}
</script>
