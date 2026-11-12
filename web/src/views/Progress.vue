<template>
  <section class="view view-progress">
    <PageHeader
      title="本组进度"
      description="用任务书、规划与源码核对项目进展，保留每次评估的证据。"
      ><template #actions
        ><RouterLink class="el-button" to="/team"
          >项目与任务书</RouterLink
        ></template
      ></PageHeader
    >
    <el-alert
      v-if="error"
      type="error"
      :title="error"
      :closable="false"
      show-icon
    /><el-button v-if="error && !team" @click="load">重新加载</el-button>
    <div v-loading="loading">
      <el-empty
        v-if="!team && !loading && !error"
        description="尚未加入课题组，请联系教师完成教学编组"
      />
      <template v-if="team">
        <el-card class="source-upload" shadow="never"
          ><template #header
            ><div class="section-title">
              <span>源码与评估</span
              ><el-tag effect="plain"
                >{{ team.team_no }} · {{ team.name }}</el-tag
              >
            </div></template
          >
          <p class="intro">
            上传ZIP后生成评估，不会运行其中的代码。最大50 MB、单文件10
            MB；请移除数据集、权重、依赖和敏感配置。
          </p>
          <label class="field-label" for="source-archive"
            >选择本地源码 ZIP</label
          ><input
            ref="fileInput"
            id="source-archive"
            type="file"
            accept=".zip"
            :disabled="busy"
            @change="file = $event.target.files[0] || null"
          />
          <div class="source-actions">
            <el-button
              type="primary"
              :disabled="!file || busy"
              :loading="busy"
              @click="upload"
              >上传并分析</el-button
            ><el-button :disabled="!data?.archive || busy" @click="refresh()"
              >重新评估已上传源码</el-button
            >
          </div>
          <div v-if="data?.archive" class="source-version">
            <span>最新源码 #{{ data.archive.id }}</span
            ><strong>{{ data.archive.filename }}</strong
            ><span
              >{{ data.archive.source_files }} 个源码文件 ·
              {{ data.archive.total_source_lines.toLocaleString() }} 行</span
            >
          </div>
        </el-card>
        <el-card class="source-upload" shadow="never"
          ><template #header
            ><div class="section-title">
              <span>从 GitHub 获取源码证据</span
              ><el-tag v-if="data?.repo_url" type="success" effect="plain"
                >已绑定</el-tag
              >
            </div></template
          >
          <p class="intro">
            绑定本组公开
            Git
            仓库后，一键拉取最近提交与代码结构生成进度快照，无需上传
            ZIP。私有仓库暂不支持。
          </p>
          <div class="source-actions">
            <el-input
              v-model="repoUrl"
              class="repo-input"
              placeholder="https://github.com/组织/仓库"
              clearable
              :disabled="busy"
            /><el-button :disabled="busy" @click="bind">保存绑定</el-button>
            <el-button
              v-if="data?.repo_url"
              type="primary"
              :loading="busy"
              @click="refreshGit"
              >从 GitHub 刷新进度</el-button
            >
          </div>
          <div v-if="data?.repo_url" class="source-version">
            <span>当前绑定：</span><strong>{{ data.repo_url }}</strong>
          </div>
        </el-card>
        <div v-if="current" class="snapshot-toolbar">
          <div>
            <el-tag
              :type="current.id === data?.current?.id ? 'primary' : 'warning'"
              >{{
                current.id === data?.current?.id ? "最新快照" : "历史快照"
              }}</el-tag
            ><span>#{{ current.id }} · {{ time(current.snapshot_at) }}</span>
          </div>
          <el-button
            v-if="current.id !== data?.current?.id"
            :disabled="busy || loading"
            @click="current = data.current"
            >回到最新</el-button
          >
        </div>
        <el-alert
          v-if="stale"
          title="任务书、规划任务、源码或工期已更新；这份快照仍使用当时的基线，请重新评估。"
          type="info"
          :closable="false"
          show-icon
        />
        <SnapshotView v-if="current" :snapshot="current" />
        <el-empty
          v-else
          description="还没有进度快照。先维护任务书与规划，再上传源码生成第一份评估。"
        />
        <el-card
          v-if="data?.history?.length"
          shadow="never"
          class="history-panel"
          ><template #header>历史快照</template>
          <p class="caption">
            选择记录回看当时的任务书、源码与建议；不同基线的估算不可直接当作实际工作量比较。
          </p>
          <svg
            class="trend"
            viewBox="0 0 800 150"
            role="img"
            aria-label="按快照顺序显示的历史估计完成度"
          >
            <line
              x1="20"
              y1="130"
              x2="780"
              y2="130"
              stroke="var(--ui-border)"
            />
            <polyline
              :points="trendPoints"
              fill="none"
              stroke="var(--ui-primary)"
              stroke-width="2"
              stroke-dasharray="5 4"
            />
            <circle
              v-for="(s, i) in timeline"
              :key="s.id"
              :cx="x(i)"
              :cy="130 - Number(s.progress_pct) * 1.1"
              r="5"
              fill="var(--ui-primary)"
            >
              <title>{{ time(s.snapshot_at) }} / {{ s.progress_pct }}%</title>
            </circle>
          </svg>
          <el-table :data="data.history"
            ><el-table-column label="评估时间" min-width="180"
              ><template #default="{ row }">{{
                time(row.snapshot_at)
              }}</template></el-table-column
            ><el-table-column
              prop="stage"
              label="阶段"
              width="100"
            /><el-table-column
              label="估计完成度"
              width="130"
            ><template #default="{ row }">{{ row.progress_pct == null ? "待核对" : row.progress_pct + "%" }}</template></el-table-column><el-table-column label="计划偏差" min-width="140"
              ><template #default="{ row }">{{
                row.metrics.schedule?.configured
                  ? row.metrics.schedule.gap_pct == null ? "待核对" : signed(row.metrics.schedule.gap_pct) + " pp"
                  : "未设置工期"
              }}</template></el-table-column
            ><el-table-column label="操作" width="110" fixed="right"
              ><template #default="{ row }"
                ><el-button
                  link
                  type="primary"
                  :disabled="busy || loading"
                  :aria-label="'查看快照' + row.id + '的依据'"
                  @click="current = row"
                  >查看依据</el-button
                ></template
              ></el-table-column
            ></el-table
          >
        </el-card>
      </template>
    </div>
  </section>
</template>
<script setup>
import { formatTime } from "../utils/time";
import SnapshotView from "../components/SnapshotView.vue";

import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";
import { api, detail } from "../api";
import {
  bindRepo,
  getProgress,
  refreshProgress,
  uploadArchive,
} from "../api/progress";

const error = ref(""),
  fileInput = ref(null);
const loading = ref(false),
  busy = ref(false),
  team = ref(null),
  data = ref(null),
  current = ref(null),
  file = ref(null),
  repoUrl = ref("");
const m = computed(() => current.value?.metrics || {}),
  schedule = computed(() => m.value.schedule || {}),
  evidence = computed(() => m.value.evidence || {});
const stale = computed(
  () =>
    current.value &&
    ((!evidence.value.archive && !evidence.value.repo_url) ||
      (evidence.value.archive &&
        data.value?.archive?.id !== evidence.value.archive.id) ||
      (data.value?.taskbookId ?? null) !==
        (evidence.value.taskbook?.id ?? null) ||
      (data.value?.plan?.version ?? null) !==
        (evidence.value.plan_version ?? null) ||
      taskBaseline(data.value?.plan?.tasks) !==
        taskBaseline(evidence.value.tasks) ||
      data.value?.schedule?.start_date !== schedule.value.start_date ||
      data.value?.schedule?.total_days !== schedule.value.total_days),
);
const taskBaseline = (tasks) =>
  JSON.stringify(
    [...(tasks || [])]
      .sort((a, b) => a.id - b.id)
      .map((t) => [
        t.id,
        t.title,
        t.status,
        t.description || "",
        t.milestone,
        t.due_date || null,
      ]),
  );
const timeline = computed(() => (data.value?.history || []).filter(s => s.progress_pct != null).reverse());
const x = (i) =>
  timeline.value.length < 2
    ? 400
    : 20 + (i * 760) / (timeline.value.length - 1);
const trendPoints = computed(() =>
  timeline.value
    .map((s, i) => x(i) + "," + (130 - Number(s.progress_pct) * 1.1))
    .join(" "),
);
const signed = (n) =>
  n == null
    ? "—"
    : (Number(n) > 0 ? "+" : "") +
      Number(n).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
const time = formatTime;
async function load() {
  loading.value = true;
  error.value = "";
  try {
    team.value = (await api.getMyTeam()).data.teams[0];
    if (!team.value) return true;
    const [p, books, plan] = await Promise.all([
      getProgress(team.value.id),
      api.listTaskBooks(),
      api.getPlan(),
    ]);
    data.value = {
      ...p.data,
      taskbookId: books.data.items[0]?.id,
      plan: plan.data.current,
    };
    repoUrl.value = p.data.repo_url || "";
    current.value = p.data.current;
    return true;
  } catch (e) {
    error.value = detail(e, "进度加载失败，请重试");
    return false;
  } finally {
    loading.value = false;
  }
}
async function refresh(source = "zip") {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    await refreshProgress(team.value.id, source);
    if (await load()) ElMessage.success("评估完成，证据已保存到快照");
    else error.value = "评估已保存，读取快照失败，请刷新页面重试";
  } catch (e) {
    error.value = detail(e, "评估失败，可保留源码重试");
  } finally {
    busy.value = false;
  }
}
const refreshGit = () => refresh("git");
async function bind() {
  if (busy.value) return;
  const url = repoUrl.value.trim();
  busy.value = true;
  error.value = "";
  try {
    const { data: result } = await bindRepo(team.value.id, url);
    if (await load()) ElMessage.success(result.message || "已保存");
  } catch (e) {
    error.value = detail(e, "绑定失败，请检查仓库地址");
  } finally {
    busy.value = false;
  }
}
async function upload() {
  if (busy.value) return;
  if (
    !file.value ||
    !file.value.name.toLowerCase().endsWith(".zip") ||
    file.value.size > 50 * 1024 * 1024
  )
    return ElMessage.error("请选择不超过50 MB的ZIP");
  busy.value = true;
  error.value = "";
  let uploaded = false;
  try {
    const form = new FormData();
    form.append("file", file.value);
    const { data: archive } = await uploadArchive(team.value.id, form);
    uploaded = true;
    data.value = { ...data.value, archive };
    await refreshProgress(team.value.id);
    const loaded = await load();
    file.value = null;
    if (fileInput.value) fileInput.value.value = "";
    if (loaded)
      ElMessage.success(
        archive.reused
          ? "源码未变化，沿用原版本；本次评估已保存"
          : "源码已上传，评估快照已保存",
      );
    else error.value = "源码与评估已保存，读取快照失败，请刷新页面重试";
  } catch (e) {
    if (uploaded) {
      await load();
      file.value = null;
      if (fileInput.value) fileInput.value.value = "";
    }
    error.value =
      (uploaded ? "源码已保存，请点击「重新评估已上传源码」，无需再次上传。原因：" : "") + detail(e, "请重试");
  } finally {
    busy.value = false;
  }
}

onMounted(load);
</script>
<style scoped>
.section-title,
.source-actions,
.snapshot-toolbar,
.snapshot-toolbar > div,
.source-version {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.section-title {
  justify-content: space-between;
}
.source-actions {
  margin: 20px 0;
}
.repo-input {
  max-width: 420px;
}
.source-version {
  border-top: 1px solid var(--ui-border);
  padding-top: 16px;
  font-size: 13px;
  color: var(--ui-muted);
}
.source-version strong {
  font-weight: 500;
  color: var(--ui-text);
  overflow-wrap: anywhere;
}
.source-upload {
  margin-bottom: 24px;
}
.snapshot-toolbar {
  justify-content: space-between;
  margin: 24px 0 12px;
  font-size: 13px;
  color: var(--ui-secondary);
}
.trend {
  width: 100%;
  height: 150px;
}
.history-panel {
  margin-top: 24px;
}
</style>
