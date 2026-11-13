<template>
  <div class="view view-personaadmin">
    <PageHeader
      title="人设与试问"
      description="维护智能体职责与提示词。保存产生新版本；试问仅用于调试，不保存为学生会话。"
    />
    <el-table :data="personas" v-loading="loading" size="small">
      <el-table-column type="expand">
        <template #default="{ row }">
          <div class="hist">
            <el-empty
              v-if="!row.history.length"
              description="尚未编辑过（当前为种子版本）"
              :image-size="50"
            />
            <el-timeline v-else style="padding-left: 6px">
              <el-timeline-item
                v-for="h in row.history"
                :key="h.version"
                :type="h.version === row.version ? 'primary' : ''"
                :timestamp="`v${h.version} · ${fmtTime(h.created_at)}`"
              >
                <div class="hist-item">
                  <span class="hist-ver">v{{ h.version }}</span>
                  <span class="hist-prompt">{{ h.system_prompt }}</span>
                  <el-button v-if="h.version !== row.version" @click="openEdit(row, h)">用 v{{ h.version }} 内容创建新版本</el-button>
                </div>
              </el-timeline-item>
            </el-timeline>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="role_name" label="角色" width="120" />
      <el-table-column prop="role_code" label="角色标识" width="140" />
      <el-table-column
        prop="description"
        label="职责描述"
        min-width="180"
        show-overflow-tooltip
      />
      <el-table-column label="版本" width="80">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">v{{ row.version }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag
            size="small"
            :type="row.status === 'enabled' ? 'success' : 'info'"
          >
            {{ row.status === "enabled" ? "启用" : "停用" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="更新时间" width="160">
        <template #default="{ row }">{{ fmtTime(row.updated_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row, null)"
            >编辑</el-button
          >
          <el-button link type="warning" size="small" @click="openTest(row)"
            >试问</el-button
          >
        </template>
      </el-table-column>
    </el-table>

    <!-- 编辑对话框 -->
    <el-dialog
      v-model="editVisible"
      :title="`编辑人设卡 · ${editing?.role_name || ''}（保存后 v${(editing?.version || 0) + 1}）`"
      width="min(720px, calc(100vw - 32px))"
    >
      <el-alert v-if="restoring" type="info" :title="`将采用 v${restoring} 的名称、职责和提示词。启停状态沿用当前值；确认保存后生成新版本。`" :closable="false" />
      <el-form label-width="70px">
        <el-form-item label="角色名">
          <el-input v-model="editForm.role_name" maxlength="50" />
        </el-form-item>
        <el-form-item label="职责描述">
          <el-input v-model="editForm.description" maxlength="200" />
        </el-form-item>
        <el-form-item label="系统提示词">
          <el-input
            v-model="editForm.system_prompt"
            type="textarea"
            :rows="12"
            placeholder="该角色的 system_prompt（决定回答风格与职责边界）"
          />
        </el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="editForm.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用（不再参与路由与会诊）</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="saving"
          :disabled="!editForm.system_prompt.trim()"
          @click="save"
        >
          保存为新版本
        </el-button>
      </template>
    </el-dialog>

    <!-- 试问调试对话框 -->
    <el-dialog
      v-model="testVisible"
      :title="`试问调试 · ${testing?.role_name || ''}（当前 v${testing?.version || 0}）`"
      width="min(720px, calc(100vw - 32px))"
    >
      <el-form label-width="70px">
        <el-form-item label="系统提示词">
          <el-input
            v-model="testForm.system_prompt"
            type="textarea"
            :rows="7"
            placeholder="留空则使用当前已保存版本；可粘贴草稿即时验证效果"
          />
        </el-form-item>
        <el-form-item label="测试问题">
          <el-input
            v-model="testForm.question"
            type="textarea"
            :rows="2"
            placeholder="用一个典型问题检验该角色的回答效果"
            @keydown.enter.exact.prevent="runTest"
          />
        </el-form-item>
      </el-form>
      <div
        v-if="testAnswer || testingnow"
        v-loading="testingnow"
        class="test-answer"
      >
        <div class="ta-label">回答（仅调试，不落库）：</div>
        <div class="ta-body" v-html="render(testAnswer)"></div>
        <div v-if="testUsage" class="ta-usage">
          tokens：{{ testUsage.prompt_tokens ?? "-" }} 入 /
          {{ testUsage.completion_tokens ?? "-" }} 出
        </div>
      </div>
      <template #footer>
        <el-button @click="testVisible = false">关闭</el-button>
        <el-button
          type="primary"
          :loading="testingnow"
          :disabled="!testForm.question.trim()"
          @click="runTest"
        >
          发送试问
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { ElMessage } from "element-plus";
import MarkdownIt from "markdown-it";
import { onMounted, reactive, ref } from "vue";
import { detail } from "../api";
import {
  listManagePersonas,
  testPersona,
  updatePersona,
} from "../api/personas";

const personas = ref([]);
const loading = ref(false);
const saving = ref(false);
const testingnow = ref(false);

const editVisible = ref(false);
const testVisible = ref(false);
const editing = ref(null);
const restoring = ref(null);
const testing = ref(null);
const editForm = reactive({
  role_name: "",
  description: "",
  system_prompt: "",
  status: "enabled",
});
const testForm = reactive({ system_prompt: "", question: "" });
const testAnswer = ref("");
const testUsage = ref(null);

const md = new MarkdownIt({ html: false, linkify: true, breaks: true });
const render = (text) => md.render(text || "");
const fmtTime = formatTime;

async function load() {
  loading.value = true;
  try {
    const { data } = await listManagePersonas();
    personas.value = data;
  } catch (e) {
    ElMessage.error(detail(e, "人设卡加载失败"));
  } finally {
    loading.value = false;
  }
}

function openEdit(row, previous) {
  restoring.value = previous?.version ?? null;
  const content = previous || row;
  editing.value = row;
  Object.assign(editForm, {
    role_name: content.role_name,
    description: content.description,
    system_prompt: content.system_prompt,
    status: row.status,
  });
  editVisible.value = true;
}

async function save() {
  saving.value = true;
  try {
    const { data } = await updatePersona(editing.value.role_code, {
      ...editForm,
    });
    ElMessage.success(`已保存为 v${data.version}`);
    editVisible.value = false;
    await load();
  } catch (e) {
    ElMessage.error(detail(e, "保存失败"));
  } finally {
    saving.value = false;
  }
}

function openTest(row) {
  testing.value = row;
  testForm.system_prompt = row.system_prompt;
  testForm.question = "";
  testAnswer.value = "";
  testUsage.value = null;
  testVisible.value = true;
}

async function runTest() {
  testingnow.value = true;
  testAnswer.value = "";
  testUsage.value = null;
  try {
    const payload = { question: testForm.question };
    if (testForm.system_prompt.trim())
      payload.system_prompt = testForm.system_prompt;
    const { data } = await testPersona(testing.value.role_code, payload);
    testAnswer.value = data.answer;
    testUsage.value = data.usage;
  } catch (e) {
    ElMessage.error(detail(e, "试问失败"));
  } finally {
    testingnow.value = false;
  }
}

onMounted(load);
</script>
