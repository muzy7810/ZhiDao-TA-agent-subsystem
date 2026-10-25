<template>
  <section class="view view-accountimport">
    <PageHeader
      title="批量导入账号"
      description="批量创建学生、助教、教师及管理员账号；教学编组由教师负责。"
    />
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
      /><el-alert
        v-if="error"
        :title="error"
        type="error"
        :closable="false"
        class="result"
      />
      <p class="intro">
        任一行无效则整批不保存。已存在的账号不会被覆盖，修改角色或重置密码请到账号管理。
      </p>
    </el-card>
  </section>
</template>
<script setup>
import { ref } from "vue";
import { http, detail } from "../api";
const fileInput = ref(null),
  file = ref(null),
  busy = ref(false),
  error = ref(""),
  result = ref("");
function choose(event) {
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
    error.value = detail(e, "导入失败，请检查表格");
  } finally {
    busy.value = false;
  }
}
</script>
