<template>
  <el-container class="view view-planview plan-page">
    <PageHeader
      title="研究规划"
      description="查看本组要做的任务，并按实际进展更新状态。"
      ><template #actions
        ><label v-if="versions.length" class="version-choice">
          <span>规划版本</span>
          <select v-model.number="viewVersion" :disabled="loading" @change="() => loadPlan()">
            <option v-for="v in versions" :key="v.version" :value="v.version">
              v{{ v.version }} · {{ v.version === versions.at(-1)?.version ? "当前" : "历史" }}
            </option>
          </select>
        </label
        ><el-button
          v-if="isLeader && !historical"
          type="primary"
          :loading="generating"
          :disabled="loading || !latestTaskBookId"
          @click="onGenerate"
          >{{ current ? "生成新版本规划" : "生成规划" }}</el-button
        ></template
      ></PageHeader
    >

    <div class="el-main" v-loading="loading">
      <el-alert
        v-if="metaError"
        :title="metaError"
        type="error"
        :closable="false"
      /><el-button v-if="metaError" @click="initialize">重新加载规划</el-button
      ><el-empty
        v-if="hasTeam === false && !metaError"
        description="还没有分到课题组。请联系课程教师完成编组。"
      />
      <el-alert v-if="generateError" :title="generateError" type="error" :closable="false" />
      <div v-if="historical" class="plan-context">
        <p><strong>正在查看历史规划 v{{ current.version }}</strong> · 历史任务只读。</p>
        <el-button @click="loadPlan(false)">返回当前规划</el-button>
      </div>
      <div v-else-if="current && latestTaskBookId && current.task_book_id !== latestTaskBookId" class="plan-context">
        <p><strong>规划仍基于较早的依据。</strong> 当前任务保留；请对照最新任务书后再决定是否生成新规划。</p>
        <RouterLink to="/team">查看最新任务书</RouterLink>
      </div>
      <div v-else-if="current" class="plan-context">
        <p>{{ doneCount }}/{{ current.tasks.length }} 项标记完成 · 由组员更新，不能作为验收结果。</p>
        <RouterLink to="/progress">有阶段成果？提交源码</RouterLink>
      </div>
      <TaskRequests
        v-if="hasTeam && isLeader && !historical"
        id="task-requests"
        tabindex="-1"
        ref="requestPanel"
        :is-leader="isLeader"
        @changed="loadPlan"
      />
      <el-alert
        v-if="hasTeam && !isLeader && !historical"
        title="新增和删除须经组长审核；普通编辑及状态更新可直接保存。"
        type="info"
        :closable="false"
      />
      <details v-if="current && !historical" class="batch-options" @toggle="bulkOpen = $event.target.open">
        <summary>批量操作任务</summary>
      <TaskBulk
        v-if="bulkOpen"
        :ids="selected"
        :tasks="current.tasks"
        :is-leader="isLeader"
        :roles="ROLES"
        @select="selected = $event"
        @changed="reloadAll"
      />
      </details>
      <el-alert
        v-if="!current && !loading && hasTeam"
        type="info"
        :closable="false"
        title="还没有研究规划。组长可录入任务书后生成规划；组员也可提交新增任务申请。"
      />
      <div v-if="!current && !loading && hasTeam" class="empty-actions">
        <RouterLink v-if="isLeader && !latestTaskBookId" class="el-button" to="/team"
          >先录入任务书</RouterLink>
        <el-button type="primary" @click="openAdd('')">{{
          isLeader ? "手动创建第一个任务" : "申请新增第一个任务"
        }}</el-button>
      </div>

      <div v-if="loading && !current" class="board">
        <div v-for="n in 3" :key="n" class="board-col">
          <div class="col-head">
            <el-skeleton :rows="0" animated style="width: 80px" />
          </div>
          <div class="col-body" style="padding-top: 4px">
            <el-skeleton :rows="4" animated style="margin-bottom: 10px" />
            <el-skeleton :rows="3" animated />
          </div>
        </div>
      </div>

      <div v-if="current" class="board">
        <div v-for="ms in board" :key="ms.name" class="board-col">
          <div class="col-head">
            <span class="col-name">{{ ms.name }}</span>
            <span class="col-count">{{ ms.tasks.length }}</span>
          </div>
          <div class="col-body">
            <div v-for="t in ms.tasks" :key="t.id" :id="'task-' + t.id" tabindex="-1" class="task-card">
              <div v-if="historical || bulkOpen" class="task-state">
                <el-checkbox
                  v-if="!historical && bulkOpen"
                  :model-value="selected.includes(t.id)"
                  @change="
                    (checked) =>
                      (selected = checked
                        ? [...selected, t.id]
                        : selected.filter((id) => id !== t.id))
                  "
                  :aria-label="'选择任务：' + t.title"
                />
                <span :class="'state-' + t.status">{{ STATUS[t.status] }}</span>
              </div>
              <div class="t-title">{{ t.title }}</div>
              <details class="task-description" v-if="t.description" :open="route.hash === '#task-' + t.id || undefined">
                <summary>查看任务说明</summary>
                <div class="t-desc">{{ t.description }}</div>
              </details>
              <div class="t-meta">
                <el-tag
                  v-if="t.role_tag"
                  size="small"
                  effect="plain"
                  type="info"
                >
                  建议分工：{{ roleLabel(t.role_tag) }}
                </el-tag>
                <span class="t-due" v-if="t.due_date"
                  >{{ t.due_date }} 截止</span
                >
              </div>
              <div v-if="statusError?.id === t.id" class="plan-context" role="alert">
                {{ statusError.message }}
                <el-button @click="loadPlan(false)">重新读取任务</el-button>
              </div>
              <div v-if="!historical" class="t-actions">
                <el-select
                  :model-value="t.status"
                  :disabled="savingStatus.has(t.id)"
                  :aria-label="'任务状态：' + t.title"
                  style="width: 110px"
                  @change="(s) => changeStatus(t, s)"
                >
                  <el-option
                    v-for="(label, key) in STATUS"
                    :key="key"
                    :label="label"
                    :value="key"
                  />
                </el-select>
                <el-button link size="small" @click="openEdit(t)"
                  >编辑</el-button
                >
                <el-popconfirm
                  :title="
                    isLeader
                      ? '确认删除该任务？'
                      : '提交删除申请？审批前任务保留。'
                  "
                  @confirm="removeTask(t)"
                >
                  <template #reference>
                    <el-button link size="small" type="danger">{{
                      isLeader ? "删除" : "申请删除"
                    }}</el-button>
                  </template>
                </el-popconfirm>
              </div>
            </div>
            <el-button class="add-btn" size="small" v-if="!historical" @click="openAdd(ms.name)">{{
              isLeader ? "新增任务" : "申请新增任务"
            }}</el-button>
          </div>
        </div>
      </div>

      <TaskRequests
        v-if="hasTeam && !isLeader && !historical"
        ref="requestPanel"
        :is-leader="false"
        @changed="loadPlan"
      />
    </div>

    <el-dialog
      v-model="dlgVisible"
      :title="editing ? '编辑任务' : isLeader ? '新建任务' : '申请新增任务'"
      width="min(480px, calc(100vw - 32px))"
    >
      <el-form label-width="70px">
        <el-form-item label="里程碑">
          <el-input
            v-model="form.milestone"
            :disabled="!!editing"
            placeholder="如：W1 需求与设计"
          />
        </el-form-item>
        <el-form-item label="任务名">
          <el-input v-model="form.title" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="负责角色">
          <el-select
            v-model="form.role_tag"
            clearable
            placeholder="建议角色"
            style="width: 100%"
          >
            <el-option
              v-for="(label, key) in ROLES"
              :key="key"
              :label="label"
              :value="key"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="截止日期">
          <el-date-picker
            v-model="form.due_date"
            type="date"
            value-format="YYYY-MM-DD"
            style="width: 100%"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlgVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveTask"
          >保存</el-button
        >
      </template>
    </el-dialog>
  </el-container>
</template>

<script setup>
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, detail } from "../api";
import TaskRequests from "../components/TaskRequests.vue";
import TaskBulk from "../components/TaskBulk.vue";

const STATUS = {
  todo: "待办",
  doing: "进行中",
  done: "已完成",
  blocked: "受阻",
};
const ROLES = {
  frontend: "前端",
  backend: "后端",
  algorithm: "算法",
  test: "测试",
  ui: "UI 设计",
  pm: "产品",
  project_manager: "项目管理",
  deploy: "部署",
};

const loading = ref(false);
const generating = ref(false);
const saving = ref(false);
const current = ref(null);
const versions = ref([]);
const viewVersion = ref(null);
const isLeader = ref(false),
  hasTeam = ref(null),
  metaError = ref("");
const latestTaskBookId = ref(null);
const dlgVisible = ref(false);
const editing = ref(null);
const form = ref({
  milestone: "",
  title: "",
  description: "",
  role_tag: null,
  due_date: null,
});
const selected = ref([]);
const bulkOpen = ref(false);
const requestPanel = ref(null);
const route = useRoute();
const savingStatus = ref(new Set());
const statusError = ref(null);
const historical = computed(() => current.value && current.value.version !== versions.value.at(-1)?.version);
async function revealTarget() {
  if (!/^#(?:task-requests|task-\d+)$/.test(route.hash)) return;
  await nextTick();
  const target = document.getElementById(route.hash.slice(1));
  target?.focus({ preventScroll: true });
  target?.scrollIntoView({ block: "start" });
}
watch(() => route.hash, revealTarget);
async function reloadAll() {
  await loadPlan();
  await requestPanel.value?.load();
}

const board = computed(() => {
  if (!current.value) return [];
  const cols = [];
  const byName = new Map();
  for (const t of current.value.tasks) {
    if (!byName.has(t.milestone)) {
      byName.set(t.milestone, { name: t.milestone, tasks: [] });
      cols.push(byName.get(t.milestone));
    }
    byName.get(t.milestone).tasks.push(t);
  }
  return cols;
});
const doneCount = computed(() =>
  current.value
    ? current.value.tasks.filter((t) => t.status === "done").length
    : 0,
);

const roleLabel = (code) => ROLES[code] || code;

async function loadPlan(keepVersion = true) {
  loading.value = true;
  metaError.value = "";
  try {
    const { data } = await api.getPlan(keepVersion ? viewVersion.value : null);
    current.value = data.current;
    statusError.value = null;
    selected.value = [];
    versions.value = data.versions;
    viewVersion.value = data.current?.version ?? null;
  } catch (e) {
    metaError.value = detail(e, "规划加载失败，请重试");
  } finally {
    loading.value = false;
  }
}

async function loadMeta() {
  try {
    metaError.value = "";
    const teamResp = await api.getMyTeam();
    hasTeam.value = !!teamResp.data.teams[0];
    if (!hasTeam.value) return;
    const tbResp = await api.listTaskBooks();
    isLeader.value =
      tbResp.data.is_leader || teamResp.data.teams[0]?.is_leader || false;
    latestTaskBookId.value = tbResp.data.items[0]?.id || null;
  } catch (e) {
    metaError.value = detail(e, "课题组信息加载失败，请重试");
  }
}

const generateError = ref("");
async function onGenerate() {
  if (generating.value || !latestTaskBookId.value || historical.value) return;
  generateError.value = "";
  if (current.value) {
    try {
      await ElMessageBox.confirm(
        "将按最新任务书生成新规划。旧任务和状态仍可在历史版本查看，不会转到新规划。继续？",
        "生成研究规划", { type: "info" },
      );
    } catch {
      return;
    }
  }
  generating.value = true;
  try {
    const { data } = await api.generatePlan(latestTaskBookId.value);
    if (data.generated_by === "taskbook")
      ElMessage.warning(
        data.generation_note || "已按任务书周计划提取，请核对验收条件",
      );
    else ElMessage.success("规划已生成");
    viewVersion.value = null;
    await loadPlan(false);
  } catch (e) {
    generateError.value = detail(e, "生成失败，请检查任务书后重试");
  } finally {
    generating.value = false;
  }
}

async function changeStatus(t, status) {
  if (savingStatus.value.has(t.id)) return;
  savingStatus.value.add(t.id);
  statusError.value = null;
  try {
    const { data } = await api.patchTask(t.id, { status });
    t.status = data.status;
  } catch (e) {
    statusError.value = { id: t.id, message: detail(e, "没能确认状态是否已保存。请先重新读取任务。") };
  } finally {
    savingStatus.value.delete(t.id);
  }
}

function openAdd(milestone) {
  if (
    current.value &&
    current.value.version !== Math.max(...versions.value.map((v) => v.version))
  ) {
    ElMessage.warning("请切换到最新规划版本后新增任务");
    return;
  }
  editing.value = null;
  form.value = {
    milestone: milestone || "",
    title: "",
    description: "",
    role_tag: null,
    due_date: null,
  };
  dlgVisible.value = true;
}

function openEdit(t) {
  editing.value = t;
  form.value = {
    milestone: t.milestone,
    title: t.title,
    description: t.description,
    role_tag: t.role_tag,
    due_date: t.due_date,
  };
  dlgVisible.value = true;
}

async function saveTask() {
  if (!form.value.milestone.trim() || !form.value.title.trim()) {
    ElMessage.warning("里程碑和任务名必填");
    return;
  }
  saving.value = true;
  try {
    if (editing.value) {
      await api.patchTask(editing.value.id, { ...form.value });
    } else {
      const { data } = await api.createTask({ ...form.value });
      ElMessage.success(
        data.pending ? "新增申请已提交，组长审核后生效" : "任务已新增",
      );
    }
    dlgVisible.value = false;
    await loadPlan();
    await requestPanel.value?.load();
  } catch (e) {
    ElMessage.error(detail(e, "保存失败"));
  } finally {
    saving.value = false;
  }
}

async function removeTask(t) {
  try {
    const { data } = await api.deleteTask(t.id);
    ElMessage.success(
      data.pending ? "删除申请已提交，审核前保留任务" : "任务已删除",
    );
    await loadPlan();
    await requestPanel.value?.load();
  } catch (e) {
    ElMessage.error(detail(e, "删除失败"));
  }
}

async function initialize() {
  loading.value = true;
  await loadMeta();
  if (hasTeam.value && !metaError.value) await loadPlan(false);
  await revealTarget();
  loading.value = false;
}
onMounted(initialize);
</script>
