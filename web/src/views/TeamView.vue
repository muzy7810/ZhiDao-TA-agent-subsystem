<template>
  <el-container class="view view-teamview team-page">
    <PageHeader
      title="我的课题组"
      description="先确认本组要交付什么。任务书更新会保留历史版本。"
      ><template #actions
        ><RouterLink class="el-button" to="/plan"
          >前往研究规划</RouterLink
        ></template
      ></PageHeader
    >

    <div class="el-main" v-loading="loading">
      <el-alert
        v-if="loadError"
        :title="loadError"
        type="error"
        :closable="false"
      />
      <el-button v-if="loadError" @click="loadTeam">重新加载课题组</el-button>
      <el-card v-if="myTeam" class="card" shadow="never">
        <template #header>
          课题任务书
          <span class="header-hint">组长录入；全组可回看历史版本</span>
        </template>
        <div v-if="isLeader && savedDraft && !editingTb" class="book-next" role="status">
          <p>这个标签页有一份未提交的草稿。{{ savedDraft.base !== (taskBooks[0]?.id ?? null) ? '保存版本已变化，请先对照当前任务书再提交。' : '' }}</p>
          <el-button type="primary" @click="restoreDraft">恢复草稿</el-button>
          <el-button @click="discardDraft">丢弃草稿</el-button>
        </div>
        <div v-if="taskBooks.length && !editingTb" class="book-cover">
          <div class="book-cover-label"><span>当前版本 <strong>v{{ taskBooks[0].version }}</strong></span></div>
          <h2>{{ taskBooks[0].title }}</h2>
          <p>{{ fmtTime(taskBooks[0].created_at) }} · {{ taskBooks[0].content.length.toLocaleString() }} 字符</p>
          <el-button @click="openTaskBook(taskBooks[0])">阅读完整任务书</el-button>
        </div>
        <el-button
          v-if="isLeader && !editingTb && !savedDraft"
          type="primary"
          @click="beginEdit"
        >
          {{ taskBooks.length ? "修改 / 提交新版本" : "录入任务书" }}
        </el-button>
        <div v-if="taskBooks.length && !editingTb" class="book-next">
          <p v-if="recentlySaved" role="status">新任务书已保存。现有规划和历史评估不会自动改写。</p>
          <RouterLink class="el-button" to="/plan">{{ isLeader ? "下一步：查看或生成规划" : "查看规划与任务" }}</RouterLink>
        </div>
        <template v-if="isLeader && editingTb">
          <p>
            粘贴正文或导入 PDF / DOCX / Markdown / TXT，预览校正后确认保存。最大
            10 MB、20000 字符；扫描件需先识别文字，原文件不保留。
          </p>
          <ol class="book-steps" aria-label="录入步骤">
            <li><span>1</span> 上传文件或粘贴正文</li>
            <li><span>2</span> 核对并修改内容</li>
            <li><span>3</span> 保存任务书</li>
          </ol>
          <input
            type="file"
            accept=".pdf,.docx,.md,.txt"
            aria-label="导入任务书文件"
            :disabled="importing || savingTb"
            @change="importFile"
          />
          <p v-if="importing" role="status">正在提取正文，完成后请核对。</p>
          <el-alert v-if="bookError" :title="bookError" type="error" :closable="false" role="alert" />
          <label class="field-label" for="taskbook-title">课题名称</label
          ><el-input
            id="taskbook-title"
            v-model="tbTitle"
            placeholder="课题名称"
            style="margin-bottom: 8px"
          />
          <label class="field-label" for="taskbook-content">任务书正文</label
          ><el-input
            id="taskbook-content"
            v-model="tbContent"
            type="textarea"
            :rows="12"
            placeholder="粘贴任务书正文（支持 Markdown）…"
          />
          <p class="header-hint">草稿保留在此浏览器标签页，仅此账号和课题组可恢复。退出登录会清除草稿；共享设备请勿留开标签页。</p>
          <p v-if="!draftStorageOk" role="status">浏览器未能保留草稿。离开前请先保存或复制正文。</p>
          <p class="book-length">{{ tbContent.length.toLocaleString() }} / 20,000 字符</p>
          <div class="tb-actions">
            <el-button
              type="primary"
              :loading="savingTb"
              :disabled="importing || !tbTitle.trim() || !tbContent.trim() || tbContent.length > 20000"
              @click="saveTaskBook"
            >
              {{ taskBooks.length ? "提交新版本" : "录入任务书" }}
            </el-button>
            <span class="header-hint"
              >提交将产生 v{{
                (taskBooks[0]?.version || 0) + 1
              }}，旧版本保留可回看</span
            >
            <el-button :disabled="importing || savingTb" @click="editingTb = false">暂离编辑</el-button>
            <el-button @click="previewImport">预览正文</el-button>
          </div>
        </template>
        <el-empty
          v-if="!taskBooks.length"
          :description="
            isLeader
              ? '录入任务书后，可生成研究规划并核对源码进度'
              : '本组尚未提交任务书，请联系组长录入'
          "
          :image-size="50"
        />
        <details v-else-if="taskBooks.length > 1" class="taskbook-current">
          <summary>查看较早的任务书（{{ taskBooks.length - 1 }} 版）</summary>
        <el-timeline style="margin-top: 12px">
          <el-timeline-item
            v-for="tb in taskBooks.slice(1)"
            :key="tb.id"
            :timestamp="`v${tb.version} · ${fmtTime(tb.created_at)}`"
            :type="tb.version === taskBooks[0].version ? 'primary' : ''"
          >
            <div class="tb-item">
              <span class="tb-title">{{ tb.title }}</span>
              <el-button
                link
                type="primary"
                size="small"
                @click="openTaskBook(tb)"
                >查看全文</el-button
              >
            </div>
          </el-timeline-item>
        </el-timeline>
        </details>
      </el-card>
      <ProjectSetup
        v-if="myTeam"
        :team-id="myTeam.id"
        :is-leader="isLeader"
        :name="myTeam.name"
        @saved="reloadTaskBooks"
      />
      <el-card class="card" shadow="never">
        <template #header>组信息</template>
        <template v-if="myTeam">
          <div class="team-line">
            <el-tag type="primary">{{ myTeam.team_no }}</el-tag>
            <span class="team-title">{{ myTeam.name }}</span>
            <span class="ta-name" v-if="myTeam.ta_name"
              >指导助教：{{ myTeam.ta_name }}</span
            >
          </div>
          <div class="skill-edit">
            <span class="label">我的技能标签：</span>
            <el-select
              v-model="myTags"
              aria-label="我的技能标签"
              multiple
              filterable
              allow-create
              default-first-option
              placeholder="选择或输入标签（最多 10 个）"
              style="width: min(420px, 100%)"
              :multiple-limit="10"
            >
              <el-option
                v-for="opt in PRESET_TAGS"
                :key="opt"
                :label="opt"
                :value="opt"
              />
            </el-select>
            <el-button type="primary" :loading="savingTags" @click="saveTags"
              >保存</el-button
            >
          </div>
        </template>
        <el-empty
          v-else-if="!loading && !loadError"
          description="尚未加入课题组，请联系教师完成教学编组"
          :image-size="60"
        />
      </el-card>

      <el-card v-if="myTeam" class="card" shadow="never">
        <template #header>成员（{{ members.length }}）</template>
        <el-table :data="members" size="small">
          <el-table-column label="姓名" width="140">
            <template #default="{ row }">
              {{ row.real_name || row.username }}
              <el-tag v-if="row.is_leader" size="small" type="warning"
                >组长</el-tag
              >
            </template>
          </el-table-column>
          <el-table-column prop="username" label="学号" width="140" />
          <el-table-column label="技能标签">
            <template #default="{ row }">
              <el-tag
                v-for="t in row.skill_tags"
                :key="t"
                size="small"
                effect="plain"
                class="tag-chip"
              >
                {{ t }}
              </el-tag>
              <span v-if="!row.skill_tags?.length" class="no-tags">未填写</span>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

    </div>

    <el-dialog
      v-model="tbDlgVisible"
      :title="
        viewTb
          ? `${viewTb.version === '草稿' ? '任务书预览' : 'v' + viewTb.version} · ${viewTb.title}`
          : ''
      "
      class="taskbook-reader"
      width="min(1040px, calc(100vw - 24px))"
      top="4vh"
      append-to-body
      destroy-on-close
    >
      <div class="reader-layout">
        <nav v-if="reader.sections.length" class="reader-index" aria-label="任务书目录">
          <strong>目录</strong>
          <button v-for="section in reader.sections" :key="section.id" type="button" @click="goToSection(section.id)">{{ section.label }}</button>
        </nav>
        <article class="tb-content reader-document" ref="readerBody" tabindex="0" aria-label="阅读正文" v-html="reader.html" />
      </div>
      <template v-if="viewTb?.version === '草稿'" #footer>
        <el-button type="primary" @click="tbDlgVisible = false">返回编辑</el-button>
      </template>
    </el-dialog>
  </el-container>
</template>

<script setup>
import { formatTime } from "../utils/time";
import { ElMessage } from "element-plus";
import MarkdownIt from "markdown-it";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, detail } from "../api";
import { workflows } from "../api/workflows";
import { useAuthStore } from "../stores/auth";
import ProjectSetup from "../components/ProjectSetup.vue";

const auth = useAuthStore(), route = useRoute();
let openedFromShortcut = false;

const PRESET_TAGS = [
  "前端",
  "后端",
  "算法",
  "测试",
  "UI",
  "产品",
  "项目管理",
  "部署",
];

const loading = ref(false);
const loadError = ref("");
const myTeam = ref(null);
const members = ref([]);
const isLeader = ref(false);
const myTags = ref([]);
const savingTags = ref(false);
const tbTitle = ref("");
const tbContent = ref("");
const savingTb = ref(false);
const taskBooks = ref([]);
const recentlySaved = ref(false);
const viewTb = ref(null);
const tbDlgVisible = ref(false);
const editingTb = ref(false);
const importing = ref(false);
const bookError = ref("");
const savedDraft = ref(null);
const draftStorageOk = ref(true);
const draftBase = ref(null);
const draftKey = computed(() => !loading.value && auth.user?.id && myTeam.value?.id && isLeader.value
  ? `zhidao:taskbook-draft:${auth.user.id}:${myTeam.value.id}` : null);
watch(draftKey, (key) => {
  savedDraft.value = null;
  if (!key) return;
  try {
    const draft = JSON.parse(sessionStorage.getItem(key));
    if (draft && typeof draft.title === "string" && typeof draft.content === "string") {
      const current = taskBooks.value[0];
      if (current?.title === draft.title.trim() && current?.content === draft.content.trim()) {
        sessionStorage.removeItem(key);
      } else savedDraft.value = draft;
    }
  } catch { draftStorageOk.value = false; }
});
watch([tbTitle, tbContent], () => {
  if (!editingTb.value || !draftKey.value) return;
  const draft = { base: draftBase.value, title: tbTitle.value, content: tbContent.value };
  const current = taskBooks.value[0];
  if (draft.title === (current?.title ?? "") && draft.content === (current?.content ?? "")) {
    discardDraft();
    return;
  }
  savedDraft.value = draft;
  try {
    sessionStorage.setItem(draftKey.value, JSON.stringify(draft));
    draftStorageOk.value = true;
  } catch { draftStorageOk.value = false; }
});
function discardDraft() {
  savedDraft.value = null;
  try { if (draftKey.value) sessionStorage.removeItem(draftKey.value); } catch { draftStorageOk.value = false; }
}
function restoreDraft() {
  const draft = savedDraft.value;
  if (!draft) return;
  draftBase.value = draft.base;
  tbTitle.value = draft.title;
  tbContent.value = draft.content;
  bookError.value = draft.base !== (taskBooks.value[0]?.id ?? null)
    ? "原草稿基于较早版本；保存前请核对当前任务书。" : "";
  editingTb.value = true;
}

function beginEdit() {
  bookError.value = "";
  draftBase.value = taskBooks.value[0]?.id ?? null;
  tbTitle.value = taskBooks.value[0]?.title || "";
  tbContent.value = taskBooks.value[0]?.content || "";
  editingTb.value = true;
}
function previewImport() {
  viewTb.value = {
    version: "草稿",
    title: tbTitle.value,
    content: tbContent.value,
  };
  tbDlgVisible.value = true;
}
async function importFile(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  if (savingTb.value || importing.value) return;
  importing.value = true;
  bookError.value = "";
  try {
    const { data } = await workflows.importDocument(file);
    tbTitle.value = data.title;
    tbContent.value = data.content;
    ElMessage.success("正文已提取，请校正并确认保存");
    previewImport();
  } catch (e) {
    bookError.value = detail(e, "未能导入文件。") + " 已保留你编辑的正文，可以重新选文件或继续编辑。";
  } finally {
    importing.value = false;
    event.target.value = "";
  }
}

const md = new MarkdownIt({ html: false, linkify: true, breaks: true });
const readerBody = ref(null);
const reader = computed(() => {
  const tokens = md.parse(viewTb.value?.content || "", {});
  const sections = [];
  tokens.forEach((token, i) => {
    if (token.type !== "heading_open" || !["h1", "h2", "h3"].includes(token.tag)) return;
    const id = "taskbook-section-" + i;
    token.attrSet("id", id);
    token.attrSet("tabindex", "-1");
    const label = tokens[i + 1]?.content?.trim();
    if (label) sections.push({ id, label });
  });
  return { sections, html: md.renderer.render(tokens, md.options, {}) };
});
function goToSection(id) {
  const target = readerBody.value?.querySelector("#" + id);
  if (!target) return;
  const scroller = readerBody.value;
  scroller.scrollTop += target.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 8;
  target.focus({ preventScroll: true });
}
const fmtTime = formatTime;

async function loadTeam() {
  loading.value = true;
  loadError.value = "";
  try {
    const { data } = await api.getMyTeam();
    const t = data.teams[0];
    myTeam.value = t || null;
    if (!t) {
      members.value = [];
      taskBooks.value = [];
      isLeader.value = false;
      return;
    }
    if (t) {
      myTeam.value = t;
      members.value = t.members;
      isLeader.value = t.is_leader;
      const me = t.members.find((m) => m.username === auth.user?.username);
      myTags.value = me?.skill_tags || [];
    }
    const tbResp = await api.listTaskBooks();
    taskBooks.value = tbResp.data.items;
    isLeader.value = isLeader.value || tbResp.data.is_leader;
  } catch (e) {
    loadError.value = detail(e, "课题组数据加载失败，请重试");
  } finally {
    loading.value = false;
  }
  await openRequestedEditor();
}
async function openRequestedEditor() {
  await nextTick();
  if (route.query.action !== "write" || openedFromShortcut || !isLeader.value || editingTb.value || loadError.value || savedDraft.value || taskBooks.value.length) return;
  openedFromShortcut = true;
  beginEdit();
  await nextTick();
  const title = document.getElementById("taskbook-title");
  title?.scrollIntoView({ block: "center" });
}
onMounted(async () => {
  await loadTeam();
  await openRequestedEditor();
});
watch(() => route.query.action, openRequestedEditor);

async function saveTags() {
  savingTags.value = true;
  try {
    await api.updateMySkills(myTags.value);
    ElMessage.success("技能标签已保存");
    const me = members.value.find((m) => m.username === auth.user?.username);
    if (me) me.skill_tags = [...myTags.value];
  } catch (e) {
    ElMessage.error(detail(e, "保存失败"));
  } finally {
    savingTags.value = false;
  }
}

async function reloadTaskBooks() {
  try {
    taskBooks.value = (await api.listTaskBooks()).data.items;
  } catch (e) {
    loadError.value = detail(e, "任务书列表刷新失败，请重新加载课题组");
  }
}

async function saveTaskBook() {
  if (savingTb.value || importing.value) return;
  savingTb.value = true;
  bookError.value = "";
  try {
    const { data } = await api.createTaskBook({
      title: tbTitle.value.trim(),
      content: tbContent.value,
    });
    ElMessage.success("任务书已录入");
    editingTb.value = false;
    discardDraft();
    tbTitle.value = "";
    tbContent.value = "";
    recentlySaved.value = true;
    taskBooks.value = [
      data,
      ...taskBooks.value.filter((book) => book.id !== data.id),
    ];
  } catch (e) {
    bookError.value = detail(e, "未能确认任务书是否保存。") + " 草稿仍在；若连接中断，请另开页面核对当前版本再重试。";
  } finally {
    savingTb.value = false;
  }
}

function openTaskBook(tb) {
  viewTb.value = tb;
  tbDlgVisible.value = true;
}
</script>

<style scoped>
.book-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  list-style: none;
  margin: 12px 0 16px;
  padding: 12px;
  border-radius: 8px;
  background: var(--ui-bg);
  color: var(--ui-secondary);
}
.book-steps li { display: flex; align-items: center; gap: 8px; }
.book-steps li span {
  display: grid;
  place-items: center;
  min-width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--ui-primary-soft);
  color: var(--ui-primary);
  font-weight: 700;
}
 .book-cover { padding: 18px; margin-bottom: 14px; border-radius: 10px; background: #edf4fe; overflow-wrap: anywhere; }
.book-cover-label { display: flex; align-items: center; gap: 8px; color: var(--ui-primary); font-size: 13px; }
.book-cover-label strong { padding: 2px 8px; border-radius: 999px; background: white; }
.book-cover h2 { margin: 8px 0 0; }
.book-cover p, .book-length { color: var(--ui-secondary); font-size: 13px; }
.book-length { text-align: end; }
.reader-layout { display: flex; gap: 20px; min-width: 0; }
.reader-index { display: grid; flex: 0 0 210px; gap: 4px; align-content: start; max-height: 65dvh; overflow: auto; }
.reader-index button { border: 0; border-radius: 4px; text-align: start; padding: 7px 8px; background: #f2f6fc; color: var(--ui-primary); font: inherit; cursor: pointer; overflow-wrap: anywhere; }
.reader-document { flex: 1; min-width: 0; max-height: 65dvh; padding: 0 12px 16px; line-height: 1.75; color: var(--ui-text); overflow-wrap: anywhere; overscroll-behavior: contain; }
.reader-document :deep(table) { display: block; max-width: 100%; overflow-x: auto; }
.reader-document :deep(th), .reader-document :deep(td) { min-width: 85px; word-break: normal; }
.reader-document :deep(pre) { white-space: pre-wrap; }
@media (max-width: 620px) {
  .book-steps { display: grid; }
  .reader-layout { flex-direction: column; gap: 8px; }
  .reader-index { flex: auto; display: flex; align-items: center; max-height: none; padding-block: 4px; overflow: auto; }
  .reader-index > * { flex: 0 0 auto; max-width: 230px; }
  .reader-document { padding-inline: 4px; max-height: 60dvh; }
}
</style>
