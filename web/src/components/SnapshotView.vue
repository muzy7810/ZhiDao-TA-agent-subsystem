<template>
  <div class="snapshot-view" v-if="snapshot">
    <section class="finding" aria-label="评估发现">
      <el-tag v-if="mismatch || rulesOnly" type="warning" effect="plain">待核对 · 暂不估计</el-tag>
      <h3>{{ finding.title }}</h3>
      <p>{{ finding.description }}</p>
      <p class="assessment-note">
        <el-icon aria-hidden="true"><InfoFilled /></el-icon>
        <span>评估供核对进展使用，不是验收结果或成绩。智导只检查资料，没有运行代码或测试。</span>
      </p>
    </section>
    <el-alert
      v-if="e.plan_taskbook_id && e.taskbook?.id && e.plan_taskbook_id !== e.taskbook.id"
      type="info"
      :closable="false"
      title="当时的规划依据是较早的任务书。请核对规划任务是否仍符合新要求。"
    />
    <el-alert
      v-if="m.warning && !mismatch"
      :title="m.assessment_mode === 'rule_fallback'
        ? '本次未使用 AI 建议；下方建议来自已记录的任务和源码结构检查。'
        : m.warning"
      type="info"
      :closable="false"
      show-icon
    />
    <el-card shadow="never" class="snapshot-section"
      ><template #header
        ><div class="section-title">
          <h3>接下来做什么</h3><span class="caption"
            >{{ m.next_steps?.length || 0 }} 条建议 · 按实际交付核验</span
          >
        </div></template
      >
      <el-empty
        v-if="!m.next_steps?.length"
        description="此快照没有保存工作建议，可结合任务书核对成果"
        :image-size="64"
      />
      <ol v-else id="snapshot-next-steps" class="next-step-list">
        <li v-for="(step, index) in visibleSteps" :key="index">
          <span class="step-index">{{
            String(index + 1).padStart(2, "0")
          }}</span>
          <div>
            <div class="step-heading">
              <h3>{{ step.action }}</h3>
              <el-tag
                :type="
                  step.priority === 'P0'
                    ? 'danger'
                    : step.priority === 'P1'
                      ? 'warning'
                      : 'info'
                "
                effect="plain"
                >{{ priorityLabels[step.priority] || step.priority }} · {{ step.source }}</el-tag
              >
            </div>
            <p>{{ formatBasis(step) }}</p>
            <p class="step-acceptance">
              <strong>怎样确认做完</strong> {{ step.acceptance }}
            </p>
          </div>
        </li>
      </ol>
      <el-button
        v-if="m.next_steps?.length > 1"
        class="expand-steps"
        :aria-expanded="stepsExpanded"
        aria-controls="snapshot-next-steps"
        @click="stepsExpanded = !stepsExpanded"
        >{{
          stepsExpanded ? "收起建议" : `查看全部 ${m.next_steps.length} 条建议`
        }}</el-button
      >
    </el-card>
    <div v-if="$slots.actions" class="snapshot-actions"><slot name="actions" /></div>
    <details :key="snapshot.id" class="metrics-details">
      <summary>查看估计、工期和详细依据</summary>
      <div class="snapshot-summary">
        <article>
          <span>{{ rulesOnly ? "项目进展待核对" : "基于证据的进度估计" }}</span
          ><strong>{{ snapshot.progress_pct == null || rulesOnly ? "待核对" : number(snapshot.progress_pct) }}<small v-if="snapshot.progress_pct != null && !rulesOnly">%</small></strong
          ><el-progress
            v-if="snapshot.progress_pct != null && !rulesOnly"
            :percentage="Number(snapshot.progress_pct)"
            :show-text="false"
          />
          <p>
            {{ snapshot.stage }} ·
            {{ m.assessment_mode === "llm" ? "规则与模型融合" : m.assessment_mode === "review" ? "核对源码" : "规则估算" }}
          </p>
        </article>
        <article>
          <span>工期参考进度</span
          ><strong
            >{{ schedule.configured ? number(schedule.expected_pct) : "—"
            }}<small v-if="schedule.configured">%</small></strong
          >
          <p>
            {{
              schedule.configured
                ? `已用 ${schedule.elapsed_days} / ${schedule.total_days} 天`
                : "尚未设置工期"
            }}
          </p>
        </article>
        <article>
          <span>与工期参考偏差</span
          ><strong :class="{ negative: schedule.gap_pct < -10 }"
            >{{ schedule.configured && !rulesOnly ? signed(schedule.gap_pct) : "—"
            }}<small v-if="schedule.gap_pct != null && !rulesOnly">pp</small></strong
          >
          <p>
            {{ rulesOnly ? "缺少可核对的项目进度" : schedule.status || "等待评估"
            }}{{
              schedule.configured ? ` · 剩余 ${schedule.remaining_days} 天` : ""
            }}
          </p>
        </article>
        <article>
          <span>任务完成率 · 人工自报</span
          ><strong
            >{{ m.task_progress == null ? "—" : Math.round(m.task_progress * 100)
            }}<small v-if="m.task_progress != null">%</small></strong
          >
          <p>需与实际成果及验收记录核对</p>
        </article>
      </div>
      <el-card shadow="never" class="snapshot-section"
        ><template #header
          ><div class="section-title">
            <span>评分与证据</span
            ><span class="caption">{{
              m.model ? "模型已参与" : "模型未参与"
            }}</span>
          </div></template
        >
        <div class="score-formula">
          <strong>{{
            m.assessment_mode === "review" ? "暂不估计完成度" : m.model
              ? `规则 ${m.rule?.progress ?? "—"}% × 50% ＋ 模型 ${m.model.progress}% × 50%`
              : `源码结构检查：${m.rule?.structure_score ?? "—"} 分（不代表项目完成）`
          }}</strong>
          <p>{{ m.rule?.formula || "旧快照未保存计算公式" }}</p>
        </div>
        <details class="evidence-details">
          <summary>查看完整评估说明</summary>
          <p v-if="m.warning" class="reason">{{ m.warning }}</p>
          <p class="reason">{{ snapshot.detail || "旧快照未保存说明" }}</p>
        </details>
        <el-table :data="m.rule?.checks || []" class="evidence-table"
          ><el-table-column
            prop="label"
            label="结构检查"
            width="130" /><el-table-column label="得分" width="100"
            ><template #default="{ row }"
              >{{ row.points }} / {{ row.maximum }}</template
            ></el-table-column
          ><el-table-column label="命中路径" min-width="240"
            ><template #default="{ row }"
              ><code v-for="path in row.paths" :key="path">{{ path }}</code
              ><span v-if="!row.paths?.length">未发现</span></template
            ></el-table-column
          ><el-table-column prop="limitation" label="解释边界" min-width="210"
        /></el-table>
        <div v-if="m.diagnostics?.length" class="source-diagnostics">
          <h3>需要核对的源码</h3>
          <ul>
            <li v-for="(d, index) in m.diagnostics" :key="index">
              <code>{{ d.path }}</code>
              <p>{{ d.issue }}</p>
            </li>
          </ul>
        </div>
      </el-card>
      <el-card shadow="never" class="snapshot-section"
        ><template #header>本次快照使用的项目资料</template>
        <dl class="baseline-grid">
          <div>
            <dt>任务书</dt>
            <dd>
              {{
                e.taskbook
                  ? `${e.taskbook.title} · v${e.taskbook.version}`
                  : "未提供"
              }}
            </dd>
          </div>
          <div>
            <dt>规划与源码</dt>
            <dd>
              {{ e.plan_version ? `规划 v${e.plan_version}` : "未创建规划" }} ·
              {{ e.archive?.filename || e.repo_url || "旧快照未记录" }}
            </dd>
          </div>
          <div>
            <dt>评估时间</dt>
            <dd>
              {{ time(snapshot.snapshot_at) }} ·
              {{ snapshot.trigger === "scheduled" ? "定时生成" : "手动生成" }}
            </dd>
          </div>
          <div>
            <dt>工期</dt>
            <dd>
              {{
                schedule.configured
                  ? `${schedule.start_date} 至 ${schedule.end_date}`
                  : "未设置"
              }}
            </dd>
          </div>
        </dl>
        <details class="evidence-details">
          <summary>任务书正文与版本依据</summary>
          <p class="caption">{{ schedule.basis }}</p>
          <pre>{{ e.taskbook?.content || "未记录任务书正文" }}</pre>
          <p class="hash">源码 SHA-256：{{ e.archive?.sha256 || "未记录" }}</p>
          <p v-if="m.source === 'git'" class="caption">
            近 7 天仓库提交 {{ m.commits_7d ?? "—" }} 次，源码净变化 {{ signed(m.net_loc_7d) }} 行；未核实贡献者身份。
          </p>
          <p v-else class="caption">
            近 7 天源码上传 {{ m.uploads_7d ?? "—" }} 次，源码净变化
            {{ signed(m.net_loc_7d) }} 行；上传次数不等于Git提交数。
          </p>
          <p class="caption">
            算法 {{ m.algorithm_version || "历史版本" }} ·
            {{ e.model_name || "未记录模型" }}
          </p>
        </details>
        <details class="evidence-details">
          <summary>任务状态与截止日期 · 快照时的基线</summary>
          <ul>
            <li v-for="task in e.tasks || []" :key="task.id">
              <strong>{{ task.title }}</strong> ·
              {{ statuses[task.status] || task.status }} ·
              {{ task.due_date || "无截止日期" }}
              <p>{{ task.description }}</p>
            </li>
          </ul>
        </details>
        <details class="evidence-details">
          <summary>
            目录与静态代码证据{{ e.tree_truncated ? "（目录已截断）" : "" }}
          </summary>
          <pre>{{ e.tree?.join("\n") || "旧快照未保存目录" }}</pre>
          <ul>
            <li v-for="code in e.code_evidence || []" :key="code.path">
              <code>{{ code.path }}</code>
              <p>
                静态语法：{{ syntax[code.syntax_status] || code.syntax_status
                }}{{ code.truncated ? " · 片段已截断" : "" }}
              </p>
              <p>
                定义：{{ code.definitions?.join("、") || "未检出" }}；导入：{{
                  code.imports?.join("、") || "未检出"
                }}
              </p>
            </li>
          </ul>
        </details>
        <ul class="caption">
          <li v-for="limit in e.limitations || []" :key="limit">{{ limit }}</li>
        </ul>
      </el-card>
    </details>
  </div>
</template>
<script setup>
import { formatTime } from "../utils/time";
import { computed, ref, watch } from "vue";
import { InfoFilled } from "@element-plus/icons-vue";
const props = defineProps({ snapshot: Object });
const m = computed(() => props.snapshot?.metrics || {}),
  e = computed(() => m.value.evidence || {}),
  schedule = computed(() => m.value.schedule || {});
const rulesOnly = computed(() => m.value.assessment_mode === "rule_fallback");
const mismatch = computed(() => m.value.evidence_alignment === "mismatch");
const finding = computed(() => {
  if (mismatch.value) return {
    title: "源码可能与任务书不符",
    description: "请核对任务书目标和所提交的源码。如果选错了版本或仓库，请更新源码后重新评估。",
  };
  if (rulesOnly.value && e.value.taskbook) return {
    title: "已记录本次项目资料和源码检查",
    description: "本次只检查了结构，无法确认实现是否符合任务书。请逐项核对源码和实际运行记录。",
  };
  if (props.snapshot?.progress_pct == null) return {
    title: "这份记录没有进度估计",
    description: "可以查看当时保存的资料，或提交新版源码生成评估。",
  };
  if (!e.value.taskbook) return {
    title: "已检查源码结构，缺少任务书供对照",
    description: "先补齐项目资料，再核对代码是否支持课程要求。",
  };
  if (m.value.evidence_alignment === "partial") return {
    title: "找到部分与任务书相关的源码",
    description: "请按下方建议核对还缺哪些成果，结合任务状态继续推进。",
  };
  return {
    title: "已记录本次项目资料和源码检查",
    description: "先查看下方的核对建议，再结合实际成果更新任务。",
  };
});
const priorityLabels = { P0: "紧急", P1: "优先", P2: "建议" };
const stepsExpanded = ref(false);
const visibleSteps = computed(() =>
  stepsExpanded.value ? m.value.next_steps : m.value.next_steps?.slice(0, 1),
);
watch(
  () => props.snapshot?.id,
  () => {
    stepsExpanded.value = false;
  },
);
const statuses = {
    todo: "待办",
    doing: "进行中",
    done: "已完成（自报）",
    blocked: "受阻",
  },
  syntax = {
    parsed: "已解析",
    parse_error: "解析失败",
    incomplete: "片段不完整",
    not_checked: "未检查语法",
  };
const formatBasis = (step) => {
  if (step.source !== "规则") return step.basis;
  return String(step.basis || "").replace(
    /^规划任务状态为(todo|doing|done|blocked)；/,
    (_, status) => "规划任务状态：" + statuses[status] + "；",
  );
};
const number = (n) =>
  n == null
    ? "—"
    : Number(n).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
const signed = (n) => (n == null ? "—" : (n > 0 ? "+" : "") + number(n));
const time = formatTime;
</script>
<style scoped>
.finding {
  border: 1px solid var(--ui-border);
  border-radius: 8px;
  background: var(--ui-surface);
  padding: 16px 20px;
  margin: 16px 0;
}
.finding h3 { margin: 8px 0; font-size: 18px; }
.finding > p { margin: 8px 0; line-height: 1.7; }
.finding .assessment-note { margin-bottom: 0; }
.snapshot-view > .el-alert { margin-bottom: 12px; }
.section-title h3 { margin: 0; font-size: 15px; }
.snapshot-actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 16px; }
.snapshot-actions :deep(.el-button + .el-button) { margin-left: 0; }
.metrics-details {
  margin: 16px 0;
  border: 1px solid var(--ui-border);
  border-radius: 8px;
  background: var(--ui-surface);
  padding: 0 16px;
}
.metrics-details > summary {
  cursor: pointer;
  padding: 12px 0;
  color: var(--ui-primary);
  line-height: 1.6;
}
.metrics-details > summary:focus-visible, .evidence-details > summary:focus-visible {
  outline: 2px solid var(--ui-primary);
  outline-offset: 2px;
}
.evidence-details pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.expand-steps {
  margin-top: 20px;
}
.snapshot-summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin: 20px 0 12px;
}
.snapshot-summary article {
  padding: 24px;
  background: var(--ui-surface);
  border: 1px solid var(--ui-border);
  border-radius: 8px;
  min-width: 0;
}
.snapshot-summary span {
  font-size: 13px;
  color: var(--ui-secondary);
}
.snapshot-summary strong {
  font-size: 30px;
  line-height: 1.3;
  font-weight: 650;
  display: block;
  margin: 16px 0;
}
.snapshot-summary small {
  font-size: 14px;
  margin-left: 4px;
  font-weight: 400;
}
.snapshot-summary p {
  font-size: 12px;
  color: var(--ui-muted);
  margin-bottom: 0;
}
.negative {
  color: var(--ui-danger);
}
.assessment-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--ui-secondary);
  font-size: 13px;
  margin: 16px 0 24px;
}
.assessment-note .el-icon {
  flex-shrink: 0;
  margin-top: 4px;
}
.snapshot-section {
  margin-bottom: 24px;
}
.section-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.next-step-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.next-step-list > li {
  display: flex;
  gap: 20px;
  padding: 20px 0;
  border-bottom: 1px solid var(--ui-border);
}
.next-step-list > li:first-child {
  padding-top: 0;
}
.next-step-list > li:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}
.step-index {
  color: var(--ui-muted);
  font:
    14px/26px ui-monospace,
    Consolas,
    monospace;
}
.next-step-list > li > div {
  min-width: 0;
  flex: 1;
}
.step-heading {
  display: flex;
  gap: 16px;
  align-items: flex-start;
  justify-content: space-between;
}
.step-heading h3 {
  margin: 0;
  font-size: 15px;
}
.step-heading .el-tag {
  flex-shrink: 0;
}
.next-step-list p {
  font-size: 13px;
  line-height: 1.9;
  color: var(--ui-secondary);
  margin: 8px 0 0;
}
.step-acceptance strong {
  color: var(--ui-text);
  font-weight: 500;
}
.score-formula {
  padding: 16px 20px;
  background: var(--ui-primary-soft);
  border: 1px solid var(--ui-primary-border);
  border-radius: 6px;
}
.score-formula p {
  font-size: 13px;
  margin-bottom: 0;
  color: var(--ui-secondary);
}
.reason {
  white-space: pre-wrap;
  line-height: 1.9;
}
.evidence-details {
  border-top: 1px solid var(--ui-border);
  padding: 16px 0;
}
.evidence-details:first-of-type {
  margin-top: 20px;
}
.evidence-details summary {
  cursor: pointer;
  line-height: 1.8;
  font-size: 14px;
  color: var(--ui-primary);
  padding: 4px 0;
}
.evidence-details[open] summary {
  margin-bottom: 16px;
}
.evidence-details p,
.evidence-details li {
  line-height: 1.9;
  font-size: 13px;
  overflow-wrap: anywhere;
}
.evidence-details li {
  margin-bottom: 16px;
}
.evidence-table code {
  display: block;
  font-size: 12px;
  white-space: normal;
  margin: 4px 0;
}
.baseline-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
  margin: 0;
}
.baseline-grid dt {
  color: var(--ui-muted);
  font-size: 12px;
  margin-bottom: 6px;
}
.baseline-grid dd {
  margin: 0;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.hash {
  font:
    12px/1.9 ui-monospace,
    Consolas,
    monospace;
  overflow-wrap: anywhere;
}
.source-diagnostics {
  border: 1px solid #fde68a;
  background: #fffbeb;
  padding: 16px;
  margin-top: 24px;
  border-radius: 6px;
}
.source-diagnostics h3 {
  color: var(--ui-warning);
  margin: 0;
}
.source-diagnostics li {
  font-size: 13px;
  color: var(--ui-warning);
}
.source-diagnostics p {
  margin: 4px 0 12px;
}
@media (max-width: 1300px) {
  .snapshot-summary {
    grid-template-columns: 1fr 1fr;
  }
}
@media (max-width: 600px) {
  .snapshot-summary {
    grid-template-columns: 1fr;
  }
  .snapshot-summary article {
    padding: 20px;
  }
  .baseline-grid {
    grid-template-columns: 1fr;
  }
  .step-heading {
    display: block;
  }
  .step-heading .el-tag {
    margin-top: 8px;
  }
  .next-step-list > li {
    gap: 12px;
  }
  .snapshot-summary strong {
    font-size: 28px;
  }
}
</style>
