<template>
  <section class="view view-progress">
    <PageHeader
      title="成果与进度"
      description="查看本组目前发现的问题、接下来要做什么，以及每次评估的依据。"
    >
      <template #actions>
        <el-button v-if="data?.history?.length" @click="historyHeading?.focus()">评估历史</el-button>
        <el-button v-if="data" @click="focusSource">提交源码</el-button>
        <RouterLink class="el-button" to="/team">项目与任务书</RouterLink>
      </template>
    </PageHeader>

    <div v-if="loadError" class="load-feedback">
      <el-alert type="error" :title="loadError" :closable="false" show-icon />
      <el-button :disabled="loading || busy" @click="needsCheck ? checkResult() : load()">重新读取进度</el-button>
    </div>
    <p v-if="loading && !data" class="caption" role="status">正在读取本组进度…</p>
    <el-empty
      v-if="!team && !loading && !loadError"
      description="尚未加入课题组，请联系课程教师完成分组。"
    >
      <RouterLink class="el-button" to="/home">回到项目工作台</RouterLink>
    </el-empty>
    <template v-if="team && data">
      <section v-if="current" aria-label="所选评估结果">
        <div class="snapshot-toolbar">
          <h2 ref="resultHeading" tabindex="-1">
            {{ isLatest ? "最新快照" : "历史快照" }}
          </h2>
          <span>#{{ current.id }} · {{ time(current.snapshot_at) }}</span>
          <el-tag effect="plain">{{ m.source === 'git' ? 'GitHub' : m.source === 'zip' ? 'ZIP' : '来源未记录' }}</el-tag>
          <el-tag v-if="evidence.taskbook?.version" effect="plain">任务书 v{{ evidence.taskbook.version }}</el-tag>
          <el-button
            v-if="!isLatest"
            :disabled="busy || loading"
            @click="showSnapshot(data.current)"
          >回到最新</el-button>
        </div>
        <el-alert
          v-if="stale"
          title="项目资料有更新。这份结果按评估当时的资料生成，请在提交源码处重新评估。"
          type="info"
          :closable="false"
          show-icon
        />
        <SnapshotView :snapshot="current">
          <template v-if="isLatest" #actions>
            <RouterLink v-if="m.evidence_alignment === 'mismatch' || m.assessment_mode === 'rule_fallback'"
              class="el-button" :to="{ path: '/chat', query: { topic: 'review-evidence' } }">问问怎样核对证据</RouterLink>
            <el-button v-if="m.evidence_alignment === 'mismatch'" @click="focusSource">
              核对并更新源码
            </el-button>
            <RouterLink v-else-if="!data.taskbookId" class="el-button" to="/team">补齐任务书</RouterLink>
            <RouterLink v-else-if="!data.plan" class="el-button" to="/plan">查看规划准备情况</RouterLink>
            <RouterLink v-else class="el-button" to="/plan">回到研究规划执行</RouterLink>
            <RouterLink v-if="m.evidence_alignment !== 'mismatch' && m.assessment_mode !== 'rule_fallback'" class="el-button" to="/chat?topic=evidence">问助教怎么核对</RouterLink>
          </template>
        </SnapshotView>
      </section>
      <el-alert
        v-else
        type="info"
        :closable="false"
        show-icon
        title="还没有进度记录"
        description="上传本组源码后，智导会检查代码结构并给出核对建议。先有任务书和规划，结果更容易对照。"
      />

      <el-card v-if="data.history?.length" shadow="never" class="history-panel">
        <template #header><h2 ref="historyHeading" tabindex="-1">评估历史</h2></template>
        <p class="caption">记录保留了评估当时的资料。任务书、规划或源码不同，不能直接比较估算分数。</p>
        <ul class="history-list">
          <li v-for="row in data.history" :key="row.id">
            <div>
              <strong>#{{ row.id }} · {{ time(row.snapshot_at) }} <span v-if="row.id === data.current?.id" class="current-mark">最新</span></strong>
              <span>任务书 {{ row.metrics?.evidence?.taskbook?.version ? 'v' + row.metrics.evidence.taskbook.version : '未记录' }} · 规划 {{ row.metrics?.evidence?.plan_version ? 'v' + row.metrics.evidence.plan_version : '未记录' }}</span>
              <span>{{ row.metrics?.source === "git" ? "GitHub" : row.metrics?.source === "zip" ? "ZIP" : "来源未记录" }} · {{ row.progress_pct == null || row.metrics?.assessment_mode === "rule_fallback" ? "待核对" : "参考估计 " + row.progress_pct + "%" }}</span>
            </div>
            <el-button
              link
              type="primary"
              :disabled="busy || loading"
              :aria-label="'查看快照' + row.id + '的依据'"
              @click="showSnapshot(row)"
            >查看依据</el-button>
          </li>
        </ul>
      </el-card>

      <el-card class="source-upload" shadow="never">
        <template #header>
          <div class="section-title">
            <h2 ref="sourceHeading" tabindex="-1">提交源码</h2>
            <el-tag effect="plain">{{ team.name }}</el-tag>
          </div>
        </template>
        <div class="method-intro">
          <h3>上传 ZIP <el-tag size="small" effect="plain" type="success">推荐</el-tag></h3>
          <p>适合本地代码和私有仓库。压缩包不超过 50 MB，单个文件不超过 10 MB。不要放密钥、数据集或依赖包。</p>
        </div>
        <label class="field-label" for="source-archive">选择本地源码 ZIP</label>
        <input
          ref="fileInput"
          id="source-archive"
          class="source-input"
          type="file"
          accept=".zip"
          :disabled="busy || loading || needsCheck"
          aria-describedby="source-feedback"
          @change="selectFile"
        />
        <div class="source-actions">
          <el-button type="primary" :disabled="!file || busy || loading || needsCheck" @click="upload">
            上传并分析
          </el-button>
          <el-button v-if="data.archive" :disabled="busy || loading || needsCheck" @click="refresh()">
            重新评估已上传源码
          </el-button>
        </div>
        <div v-if="data.archive" class="source-version">
          <span>已保存 ZIP #{{ data.archive.id }}</span>
          <strong>{{ data.archive.filename }}</strong>
          <span>{{ data.archive.source_files }} 个源码文件</span>
        </div>

        <p v-if="data.github_available === false" class="caption">
          暂时无法从 GitHub 读取源码。请上传 ZIP；已有的 GitHub 评估仍可在历史中查看。
        </p>
        <div v-else class="git-method">
          <el-button
            :aria-expanded="gitOpen"
            aria-controls="source-git"
            @click="gitOpen = !gitOpen"
          >{{ gitOpen ? "收起 GitHub 选项" : "使用公开 GitHub 仓库" }}</el-button>
          <el-tag v-if="data.repo_url" effect="plain">已绑定公开仓库</el-tag>
        </div>
        <section v-if="data.github_available !== false" id="source-git" v-show="gitOpen" class="git-panel" aria-label="公开 GitHub 仓库">
          <p>只有已公开的仓库可直接读取。私有仓库请上传 ZIP，不必把仓库改成公开。</p>
          <label class="field-label" for="source-repo">公开 GitHub 仓库地址</label>
          <div class="source-actions repo-actions">
            <el-input
              id="source-repo"
              v-model="repoUrl"
              class="repo-input"
              placeholder="https://github.com/组织/仓库"
              clearable
              :disabled="busy || loading || needsCheck"
              @keydown.enter.prevent="repoUrl.trim() && bind()"
            />
            <el-button :disabled="!repoUrl.trim() || !repoChanged || busy || loading || needsCheck" @click="bind()">保存绑定</el-button>
            <el-button
              v-if="data.repo_url"
              type="primary"
              :disabled="repoChanged || busy || loading || needsCheck"
              @click="refresh('git')"
            >从 GitHub 刷新进度</el-button>
          </div>
          <p v-if="repoChanged && data.repo_url" class="caption">地址已修改，请先保存再刷新。</p>
          <div v-if="data.repo_url" class="source-version">
            <span>当前绑定：</span>
            <strong>{{ data.repo_url }}</strong>
            <el-button link :disabled="busy || loading || needsCheck" @click="unbind">解除绑定</el-button>
          </div>
        </section>

        <div id="source-feedback" class="source-feedback" :class="{ visible: activity || outcome || error || needsCheck }">
          <p class="inline-status" role="status">{{ activity || outcome }}</p>
          <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon />
          <el-button
            v-if="needsCheck"
            :disabled="busy || loading"
            @click="checkResult"
          >先查看最新结果</el-button>
          <el-button v-if="outcome && !busy && !error && current && evaluated" link type="primary" @click="showSnapshot(data.current)">
            查看本次评估
          </el-button>
        </div>
      </el-card>

    </template>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from "vue";
import { useAuthStore } from "../stores/auth";
import { ElMessageBox } from "element-plus";
import { api, detail } from "../api";
import { bindRepo, getProgress, refreshProgress, uploadArchive } from "../api/progress";
import SnapshotView from "../components/SnapshotView.vue";
import { formatTime as time } from "../utils/time";

const loadError = ref(""),
  error = ref(""),
  outcome = ref(""),
  activity = ref(""),
  needsCheck = ref(false),
  evaluated = ref(false),
  loading = ref(false),
  team = ref(null),
  data = ref(null),
  current = ref(null),
  file = ref(null),
  fileInput = ref(null),
  sourceHeading = ref(null),
  resultHeading = ref(null),
  historyHeading = ref(null),
  gitOpen = ref(false),
  repoUrl = ref("");

const auth = useAuthStore();
let pendingAssessment = null;
let assessmentScope = "";

function storePending(value) {
  pendingAssessment = value;
  if (!assessmentScope) return;
  try {
    if (value) sessionStorage.setItem(assessmentScope, JSON.stringify(value));
    else sessionStorage.removeItem(assessmentScope);
  } catch { /* The same page can still reconcile the request. */ }
}

function useAssessmentScope(teamId) {
  const scope = auth.user?.id && teamId ? `zhidao:assessment:${auth.user.id}:${teamId}` : "";
  if (scope === assessmentScope) return;
  assessmentScope = scope;
  pendingAssessment = null;
  try {
    const saved = scope && JSON.parse(sessionStorage.getItem(scope));
    if (saved && ["zip", "git"].includes(saved.source) && /^[0-9a-f-]{36}$/i.test(saved.key)) {
      pendingAssessment = saved;
      needsCheck.value = true;
    }
  } catch { /* Ignore unavailable or malformed browser storage. */ }
}

const busy = computed(() => Boolean(activity.value));
const repoChanged = computed(() => repoUrl.value.trim() !== (data.value?.repo_url || ""));
const isLatest = computed(() => current.value?.id === data.value?.current?.id);
const m = computed(() => current.value?.metrics || {});
const schedule = computed(() => m.value.schedule || {});
const evidence = computed(() => m.value.evidence || {});
const stale = computed(
  () =>
    current.value && isLatest.value &&
    ((!evidence.value.archive && !evidence.value.repo_url) ||
      (evidence.value.archive && data.value?.archive?.id !== evidence.value.archive.id) ||
      (evidence.value.repo_url && data.value?.repo_url !== evidence.value.repo_url) ||
      (data.value?.taskbookId ?? null) !== (evidence.value.taskbook?.id ?? null) ||
      (data.value?.plan?.version ?? null) !== (evidence.value.plan_version ?? null) ||
      taskBaseline(data.value?.plan?.tasks) !== taskBaseline(evidence.value.tasks) ||
      (data.value?.schedule?.start_date ?? null) !== (schedule.value.start_date ?? null) ||
      (data.value?.schedule?.total_days ?? null) !== (schedule.value.total_days ?? null)),
);
const taskBaseline = (tasks) =>
  JSON.stringify(
    [...(tasks || [])]
      .sort((a, b) => a.id - b.id)
      .map((t) => [t.id, t.title, t.status, t.description || "", t.milestone, t.due_date || null]),
  );

function focusSource() {
  sourceHeading.value?.focus();
}

async function showSnapshot(snapshot) {
  current.value = snapshot;
  await nextTick();
  resultHeading.value?.focus();
}

async function load(requestKey) {
  loading.value = true;
  loadError.value = "";
  try {
    team.value = (await api.getMyTeam()).data.teams[0] || null;
    useAssessmentScope(team.value?.id);
    if (!team.value) {
      data.value = current.value = null;
      return true;
    }
    const [p, books, plan] = await Promise.all([
      getProgress(team.value.id, 30, typeof requestKey === "string" ? requestKey : undefined), api.listTaskBooks(), api.getPlan(),
    ]);
    data.value = { ...p.data, taskbookId: books.data.items[0]?.id, plan: plan.data.current };
    repoUrl.value = p.data.repo_url || "";
    current.value = p.data.current;
    return true;
  } catch (e) {
    loadError.value = detail(e, "进度暂时无法读取，请重试。");
    return false;
  } finally {
    loading.value = false;
  }
}

function clearFeedback() {
  error.value = outcome.value = "";
  needsCheck.value = evaluated.value = false;
}

function selectFile(event) {
  clearFeedback();
  file.value = event.target.files[0] || null;
  if (file.value && (!file.value.name.toLowerCase().endsWith(".zip") || !file.value.size || file.value.size > 50 * 1024 * 1024)) {
    error.value = "请选择不超过 50 MB 的非空 ZIP 压缩包。";
    file.value = null;
    event.target.value = "";
  }
}

async function checkResult() {
  if (await load(pendingAssessment?.key)) {
    error.value = "";
    needsCheck.value = false;
    const saved = data.value?.requested_snapshot;
    if (saved) {
      storePending(null);
      outcome.value = "已读取到新的评估记录 #" + saved.id + "，请核对使用的源码版本。";
      evaluated.value = true;
      await showSnapshot(saved);
    } else {
      outcome.value = "还未找到本次评估。你可以用同一请求重试，无需重新上传。";
    }
  }
}

async function assess(source) {
  activity.value = source === "git"
    ? "正在读取公开仓库并评估。仓库较大时可能需要几分钟…"
    : "源码已保存，正在核对项目资料和代码结构。无需重复上传…";
  const requestedArchive = source === "zip" ? data.value.archive?.id : null;
  const requestedRepo = source === "git" ? data.value.repo_url : null;
  if (pendingAssessment?.source !== source) {
    storePending({ source, key: crypto.randomUUID() });
  }
  const { data: result } = await refreshProgress(team.value.id, source, pendingAssessment.key);
  activity.value = "评估已保存，正在读取最新结果…";
  if (await load()) {
    storePending(null);
    const usedEvidence = result.metrics?.evidence;
    const changed = (requestedArchive && usedEvidence?.archive?.id !== requestedArchive)
      || (requestedRepo && usedEvidence?.repo_url !== requestedRepo);
    if (changed) {
      outcome.value = "期间本组源码来源有变化。请先打开评估依据，核对使用的是哪一版源码。";
    } else if (data.value.current?.id !== result.id) {
      outcome.value = "评估已保存。本组已有更新的记录，可在历史快照中找到本次记录 #" + result.id + "。";
    } else {
      outcome.value = "评估已保存，可查看发现和下一步建议。";
      await showSnapshot(data.value.current);
    }
    evaluated.value = data.value.current?.id === result.id;
  } else {
    error.value = "评估已保存，只是结果还未读到。请先读取最新结果，无需再次评估。";
    needsCheck.value = true;
  }
}

function assessmentError(e, source) {
  if (!e.response || [500, 502, 504].includes(e.response.status)) {
    needsCheck.value = true;
    error.value = "连接中断，暂时无法确认评估是否保存。请先查看最新结果，再决定是否重试。";
  } else {
    if (e.response.status < 500 && e.response.status !== 409) storePending(null);
    const recovery = source === "git" ? "请检查仓库是否公开后再刷新。"
      : "源码已保存，请点击「重新评估已上传源码」，无需再次上传。";
    error.value = recovery + " " + detail(e, "暂时无法评估。");
  }
}

async function refresh(source = "zip") {
  if (busy.value || loading.value || needsCheck.value) return;
  clearFeedback();
  try {
    await assess(source);
  } catch (e) {
    assessmentError(e, source);
  } finally {
    activity.value = "";
  }
}

async function bind(url = repoUrl.value.trim()) {
  if (busy.value || loading.value || needsCheck.value || (url && !repoChanged.value)) return;
  clearFeedback();
  activity.value = url ? "正在保存仓库地址…" : "正在解除仓库绑定…";
  try {
    const { data: result } = await bindRepo(team.value.id, url);
    data.value = { ...data.value, repo_url: result.repo_url || "" };
    repoUrl.value = data.value.repo_url;
    outcome.value = url ? "仓库已绑定。点击「从 GitHub 刷新进度」生成评估。" : "已解除绑定，历史记录仍可查看。";
  } catch (e) {
    error.value = detail(e, "绑定未能保存，请检查仓库地址后重试。");
  } finally {
    activity.value = "";
  }
}

async function unbind() {
  try {
    await ElMessageBox.confirm("解除绑定会影响全组后续的 GitHub 刷新，已生成的历史记录不受影响。", "解除仓库绑定", {
      confirmButtonText: "确认解除", cancelButtonText: "保留绑定", type: "warning",
    });
  } catch {
    return;
  }
  await bind("");
}

async function upload() {
  if (busy.value || loading.value || needsCheck.value || !file.value) return;
  clearFeedback();
  activity.value = "正在上传 ZIP 并检查文件。请不要关闭页面…";
  let uploaded = false;
  try {
    const form = new FormData();
    form.append("file", file.value);
    const { data: archive } = await uploadArchive(team.value.id, form);
    uploaded = true;
    storePending(null);
    data.value = { ...data.value, archive };
    file.value = null;
    if (fileInput.value) fileInput.value.value = "";
    await assess("zip");
  } catch (e) {
    if (uploaded) assessmentError(e, "zip");
    else error.value = detail(e, "没有确认收到 ZIP。请检查网络后重试上传。");
  } finally {
    activity.value = "";
  }
}

onMounted(async () => {
  if (await load() && needsCheck.value) await checkResult();
});
</script>
<style scoped>
.section-title, .source-actions, .snapshot-toolbar, .source-version, .git-method {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.section-title { justify-content: space-between; }
.section-title :deep(.el-tag) {
  height: auto;
  min-height: 24px;
  max-width: 100%;
  white-space: normal;
  overflow-wrap: anywhere;
}
.snapshot-toolbar h2, .section-title h2, .history-panel h2 { margin: 0; font-size: 17px; }
.method-intro h3 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
.method-intro p, .git-panel p { color: var(--ui-secondary); font-size: 13px; line-height: 1.7; margin: 8px 0 16px; }
.source-actions { margin: 12px 0; }
.source-actions .el-button + .el-button { margin-left: 0; }
.source-input { display: block; max-width: 100%; }
.repo-input { width: min(100%, 420px); }
.repo-actions { align-items: flex-start; }
.source-version { color: var(--ui-secondary); font-size: 13px; }
.source-version strong { color: var(--ui-text); overflow-wrap: anywhere; min-width: 0; }
.source-upload, .history-panel { margin-top: 20px; }
.git-method { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--ui-border); }
.git-panel { margin-top: 12px; }
.snapshot-toolbar { margin-bottom: 12px; }
.snapshot-toolbar > span { color: var(--ui-secondary); font-size: 13px; }
.source-feedback.visible { margin-top: 16px; }
.source-feedback .el-button, .load-feedback .el-button { margin: 8px 0 0; }
.inline-status { background: var(--ui-primary-soft); padding: 12px; border-radius: 6px; font-size: 14px; }
.inline-status:empty { margin: 0; padding: 0; }
.history-list { list-style: none; margin: 0; padding: 0; }
.history-list li { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--ui-border); }
.history-list li:last-child { border: 0; }
.history-list strong, .history-list span { display: block; overflow-wrap: anywhere; }
.history-list span { color: var(--ui-secondary); font-size: 12px; margin-top: 4px; }
.history-list .el-button { min-height: 32px; }
h2[tabindex="-1"]:focus { outline: 2px solid var(--ui-primary); outline-offset: 4px; scroll-margin-top: 84px; }
.history-list .current-mark { display: inline-block; margin-inline-start: 6px; padding: 1px 8px; border-radius: 12px; background: #edf4ff; color: var(--ui-primary); }
</style>
