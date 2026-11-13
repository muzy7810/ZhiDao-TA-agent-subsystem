<template>
  <section class="view view-accountimport">
    <PageHeader
      title="批量导入账号"
      description="批量创建学生、助教、教师及管理员账号；教学编组由教师负责。"
    ><template #actions><RouterLink class="el-button" to="/admin/users">返回账号管理</RouterLink></template></PageHeader>
    <el-card shadow="never"
      ><ol class="import-steps">
        <li>下载模板，按文本填写账号、姓名、角色和初始密码。</li>
        <li>选择表格并确认导入；最多500行、2MB。</li>
        <li>将初始密码交给对应用户，首次登录后需修改。</li>
      </ol>
      <el-button @click="download">下载账号模板</el-button
      ><label class="field-label" for="account-import">账号表格（.xlsx）</label
      ><input
        id="account-import"
        ref="fileInput"
        type="file"
        accept=".xlsx"
        aria-label="账号导入表格"
        :disabled="busy"
        @change="choose"
      /><el-button
        type="primary"
        :disabled="!file || busy"
        :loading="busy"
        @click="upload"
        >确认导入账号</el-button
      >
      <el-alert
        v-if="result"
        :title="result"
        type="success"
        :closable="false"
        class="result"
      />
      <div v-if="error" class="result" role="alert">
        <p><strong>{{ errorTitle }}</strong></p>
        <ul><li v-for="message in error.split('；')" :key="message">{{ message }}</li></ul>
        <p>{{ errorHelp }}</p>
      </div>
      <RouterLink v-if="result || unknownResult" class="el-button" to="/admin/users">查看账号列表</RouterLink>
      <p class="intro">
        任一行无效则整批不保存。已存在的账号不会被覆盖，修改角色或重置密码请到账号管理。
      </p>
    </el-card>
  </section>
</template>
<script setup>
import { computed, ref } from "vue";
import { http, detail } from "../api";
const fileInput = ref(null),
  file = ref(null),
  busy = ref(false),
  error = ref(""),
  result = ref(""),
  importRejected = ref(false),
  unknownResult = ref(false);
const errorTitle = computed(() => unknownResult.value ? "暂未确认导入结果" : importRejected.value ? "这批账号未导入" : "无法继续");
const errorHelp = computed(() => unknownResult.value
  ? "请先到账号管理查找这些账号，再决定是否重新导入。"
  : importRejected.value ? "按上面的行号修改表格，保存后重新选择文件。" : "请检查文件或重新下载模板。");
function choose(event) {
  importRejected.value = unknownResult.value = false;
  file.value = event.target.files?.[0] || null;
  error.value = "";
  result.value = "";
}
async function download() {
  try {
    const { data } = await http.get("/admin/users/import-template", {
      responseType: "blob",
    });
    const url = URL.createObjectURL(data);
    const a = document.createElement("a");
    a.href = url;
    a.download = "accounts.xlsx";
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    importRejected.value = unknownResult.value = false;
    error.value = detail(e, "模板下载失败");
  }
}
async function upload() {
  if (!file.value || busy.value) return;
  if (
    !file.value.name.toLowerCase().endsWith(".xlsx") ||
    file.value.size > 2 * 1024 * 1024
  ) {
    error.value = "请选择不超过2MB的.xlsx文件";
    return;
  }
  busy.value = true;
  importRejected.value = unknownResult.value = false;
  error.value = "";
  result.value = "";
  try {
    const form = new FormData();
    form.append("file", file.value);
    const { data } = await http.post("/admin/users/import", form);
    result.value = `已创建 ${data.created} 个账号`;
    file.value = null;
    if (fileInput.value) fileInput.value.value = "";
  } catch (e) {
    unknownResult.value = !e.response || e.response.status >= 500;
    importRejected.value = !unknownResult.value;
    error.value = detail(e, "没有收到导入确认。");
  } finally {
    busy.value = false;
  }
}
</script>
