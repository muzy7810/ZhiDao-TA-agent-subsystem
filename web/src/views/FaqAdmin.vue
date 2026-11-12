<template>
  <div class="view view-faqadmin">
    <PageHeader
      title="FAQ 审核与维护"
      description="审核候选问题、维护标准答案；确认入库后供学生检索与问答匹配。"
    />
    <el-tabs v-model="tab">
      <el-tab-pane label="候选审核队列" name="candidates">
        <p>仅显示所带组的候选。发布后所有用户可见；发布前请改成通用问法并移除个人或组内信息。</p>
        <el-table :data="candidates" v-loading="loading" size="small">
          <el-table-column
            prop="question"
            label="原始问题"
            min-width="240"
            show-overflow-tooltip
          />
          <el-table-column prop="frequency" label="频次" width="70" />
          <el-table-column prop="created_at" label="首次提问" width="160">
            <template #default="{ row }">{{
              fmtTime(row.created_at)
            }}</template>
          </el-table-column>
          <el-table-column label="操作" width="100">
            <template #default="{ row }">
              <el-button
                link
                type="primary"
                size="small"
                @click="openConfirm(row)"
                >审核入库</el-button
              >
            </template>
          </el-table-column>
          <template #empty
            >暂无候选问题（学生提问未命中 FAQ 时自动沉淀）</template
          >
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="已入库维护" name="confirmed">
        <div class="toolbar">
          <el-button type="primary" size="small" @click="openCreate"
            >＋ 手动新建 FAQ</el-button
          >
        </div>
        <el-table :data="confirmed" v-loading="loading" size="small">
          <el-table-column
            prop="question"
            label="标准问法"
            min-width="220"
            show-overflow-tooltip
          />
          <el-table-column
            prop="answer"
            label="标准答案"
            min-width="260"
            show-overflow-tooltip
          />
          <el-table-column label="标签" width="150">
            <template #default="{ row }">
              <el-tag
                v-for="tg in row.tags"
                :key="tg"
                size="small"
                effect="plain"
                style="margin-right: 4px"
                >{{ tg }}</el-tag
              >
            </template>
          </el-table-column>
          <el-table-column prop="frequency" label="命中" width="70" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag
                :type="row.status === 'confirmed' ? 'success' : 'info'"
                size="small"
              >
                {{ row.status === "confirmed" ? "启用" : "停用" }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="170">
            <template #default="{ row }">
              <el-button link size="small" @click="openEdit(row)"
                >编辑</el-button
              >
              <el-button
                link
                size="small"
                :type="row.status === 'confirmed' ? 'warning' : 'success'"
                @click="toggle(row)"
              >
                {{ row.status === "confirmed" ? "停用" : "启用" }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <el-dialog
      v-model="dlg"
      :title="dlgTitle"
      width="min(560px, calc(100vw - 32px))"
    >
      <el-form label-width="80px">
        <el-form-item label="标准问法">
          <el-input
            v-model="form.question"
            placeholder="规范化的问法（用于匹配学生提问）"
          />
        </el-form-item>
        <el-form-item label="标准答案">
          <el-input
            v-model="form.answer"
            type="textarea"
            :rows="5"
            placeholder="支持 Markdown"
          />
        </el-form-item>
        <el-form-item label="标签">
          <el-select
            v-model="form.tags"
            multiple
            filterable
            allow-create
            placeholder="如：部署 / 进度 / 选型"
            style="width: 100%"
          >
            <el-option v-for="t in PRESET" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save"
          >保存</el-button
        >
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, inject, onMounted, ref } from "vue";
import {
  confirmFaq,
  createFaq,
  faqCandidates,
  patchFaq,
  searchFaq,
} from "../api/faq";
import { detail } from "../api";

const PRESET = ["部署", "进度", "选型", "联调", "环境", "测试", "需求", "其他"];
const setFaqPendingCount = inject("setFaqPendingCount", () => {});
const tab = ref("candidates");
const loading = ref(false);
const saving = ref(false);
const candidates = ref([]);
const confirmed = ref([]);
const dlg = ref(false);
const editing = ref(null); // null=新建/审核入库；对象=编辑
const form = ref({ question: "", answer: "", tags: [] });

const dlgTitle = computed(() =>
  editing.value === "confirm"
    ? "审核候选入库"
    : editing.value
      ? "编辑 FAQ"
      : "新建 FAQ",
);

const fmtTime = (iso) =>
  formatTime(iso, {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });

async function load() {
  loading.value = true;
  try {
    const [cand, conf] = await Promise.all([faqCandidates(), searchFaq({})]);
    candidates.value = cand.data;
    setFaqPendingCount(cand.data.length);
    confirmed.value = conf.data.filter(
      (f) => f.status === "confirmed" || f.status === "disabled",
    );
  } catch (e) {
    setFaqPendingCount(null);
    ElMessage.error(detail(e, "加载失败"));
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editing.value = null;
  form.value = { question: "", answer: "", tags: [] };
  dlg.value = true;
}

function openConfirm(row) {
  editing.value = "confirm";
  confirmTarget = row.id;
  form.value = { question: row.question, answer: "", tags: [] };
  dlg.value = true;
}

function openEdit(row) {
  editing.value = row;
  form.value = {
    question: row.question,
    answer: row.answer,
    tags: [...(row.tags || [])],
  };
  dlg.value = true;
}

async function save() {
  if (!form.value.question.trim() || !form.value.answer.trim()) {
    ElMessage.warning("标准问法和答案必填");
    return;
  }
  saving.value = true;
  try {
    if (editing.value === "confirm") {
      await confirmFaq(confirmTarget, { ...form.value });
      ElMessage.success("已入库，学生提问命中时将直接返回");
    } else if (editing.value) {
      await patchFaq(editing.value.id, { ...form.value });
      ElMessage.success("已保存");
    } else {
      await createFaq({ ...form.value });
      ElMessage.success("FAQ 已创建");
    }
    dlg.value = false;
    await load();
  } catch (e) {
    ElMessage.error(detail(e, "保存失败"));
  } finally {
    saving.value = false;
  }
}

let confirmTarget = null;

async function toggle(row) {
  const toDisabled = row.status === "confirmed";
  try {
    await ElMessageBox.confirm(
      toDisabled
        ? "停用后学生提问不再命中该 FAQ，确认停用？"
        : "确认重新启用该 FAQ？",
      "确认",
      { type: "warning" },
    );
  } catch {
    return;
  }
  try {
    await patchFaq(row.id, { status: toDisabled ? "disabled" : "confirmed" });
    ElMessage.success(toDisabled ? "已停用" : "已启用");
    await load();
  } catch (e) {
    ElMessage.error(detail(e, "操作失败"));
  }
}

onMounted(load);
</script>
