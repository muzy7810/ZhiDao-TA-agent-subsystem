<template>
  <el-dialog
    v-model="opened"
    title="发送站内提醒"
    width="min(560px,94vw)"
    :close-on-click-modal="!sending"
  >
    <p class="intro">
      发送给所选组当前的全部正常学生账号；每位成员分别记录已读。
    </p>
    <el-form label-position="top" :disabled="sending">
      <el-form-item label="课题组"
        ><el-select v-model="teamId" placeholder="选择课题组"
          ><el-option
            v-for="t in teams"
            :key="t.id"
            :label="t.team_no + ' · ' + t.name"
            :value="t.id" /></el-select
      ></el-form-item>
      <el-form-item label="提醒模板"
        ><el-select v-model="kind" @change="applyTemplate"
          ><el-option
            v-for="(t, k) in templates"
            :key="k"
            :label="t.title"
            :value="k" /></el-select
      ></el-form-item>
      <el-form-item label="标题"
        ><el-input v-model="title" maxlength="200"
      /></el-form-item>
      <el-form-item label="内容"
        ><el-input
          v-model="content"
          type="textarea"
          :rows="6"
          maxlength="5000"
          show-word-limit
      /></el-form-item>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer
      ><el-button :disabled="sending" @click="opened = false">取消</el-button
      ><el-button
        type="primary"
        :loading="sending"
        :disabled="!teamId || !title.trim() || !content.trim()"
        @click="send"
        >确认发送</el-button
      ></template
    >
  </el-dialog>
</template>
<script setup>
import { ref } from "vue";
import { ElMessage } from "element-plus";
import { http, detail } from "../api";
const emit = defineEmits(["sent"]);
const opened = ref(false),
  sending = ref(false),
  teams = ref([]),
  teamId = ref(null),
  kind = ref("lag"),
  title = ref(""),
  content = ref(""),
  error = ref("");
const templates = {
  lag: {
    title: "进度跟进提醒",
    content:
      "请对照任务书与研究规划核对当前进展，更新任务状态并提交源码。若存在阻塞，请说明原因和需要的帮助。",
  },
  inactive: {
    title: "源码更新提醒",
    content:
      "目前已有一段时间没有收到新的源码，请提交当前版本或说明本周进展。上传记录不代表全部本地开发活动。",
  },
  test: {
    title: "测试证据提醒",
    content:
      "请补充核心链路的测试用例与执行结果，记录失败项及修复安排。如测试在独立仓库，请提供可核验的说明。",
  },
};
function newKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const h = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return (
    h.slice(0, 8) +
    "-" +
    h.slice(8, 12) +
    "-" +
    h.slice(12, 16) +
    "-" +
    h.slice(16, 20) +
    "-" +
    h.slice(20)
  );
}
let requestKey = "",
  lastBody = "";
function applyTemplate() {
  title.value = templates[kind.value].title;
  content.value = templates[kind.value].content;
}
function open(list, id = null) {
  teams.value = list;
  teamId.value = id;
  error.value = "";
  kind.value = "lag";
  applyTemplate();
  requestKey = newKey();
  lastBody = "";
  opened.value = true;
}
async function send() {
  sending.value = true;
  error.value = "";
  try {
    const fingerprint = JSON.stringify([
      teamId.value,
      title.value,
      content.value,
    ]);
    if (lastBody && lastBody !== fingerprint) requestKey = newKey();
    lastBody = fingerprint;
    const { data } = await http.post("/teams/" + teamId.value + "/notify", {
      title: title.value,
      content: content.value,
      request_key: requestKey,
    });
    ElMessage.success("已发送给" + data.recipients + "位组员");
    opened.value = false;
    emit("sent");
  } catch (e) {
    error.value = detail(e, "发送失败，可重试");
  } finally {
    sending.value = false;
  }
}
defineExpose({ open });
</script>
