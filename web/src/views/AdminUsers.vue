<template>
  <section v-loading="loading" class="view view-adminusers">
    <PageHeader
      title="账号管理"
      description="创建和维护平台账号；停用保留历史，新建或重置后首次登录需改密。"
    ><template #actions><RouterLink class="el-button" to="/admin/users/import">从表格导入账号</RouterLink></template></PageHeader>

    <div class="toolbar">
      <el-input
        v-model="q"
        aria-label="搜索账号或姓名"
        placeholder="搜索账号 / 姓名"
        clearable
        @keyup.enter="search"
      />
      <el-select
        v-model="role"
        aria-label="筛选角色"
        placeholder="全部角色"
        clearable
        @change="search"
      >
        <el-option
          v-for="(label, key) in roles"
          :key="key"
          :value="key"
          :label="label"
        />
      </el-select>
      <el-button @click="search">查询</el-button>
      <el-button type="primary" @click="edit()">创建账号</el-button>
    </div>
    <el-table class="account-table" :data="items">
      <el-table-column prop="username" label="账号" min-width="130" />
      <el-table-column prop="real_name" label="姓名" min-width="100" />
      <el-table-column label="角色" width="90"
        ><template #default="{ row }">{{
          roles[row.role]
        }}</template></el-table-column
      >
      <el-table-column label="状态" width="100"
        ><template #default="{ row }">{{
          row.status === "active" ? "正常" : "已停用"
        }}</template></el-table-column
      >
      <el-table-column label="操作" min-width="230"
        ><template #default="{ row }">
          <el-button link @click="edit(row)">编辑</el-button>
          <el-button
            link
            :disabled="row.id === auth.user?.id"
            @click="toggle(row)"
            >{{ row.status === "active" ? "停用" : "启用" }}</el-button
          >
          <el-button link @click="openReset(row)">{{
            row.id === auth.user?.id ? "修改密码" : "重置密码"
          }}</el-button>
        </template></el-table-column
      >
    </el-table>

    <ul class="account-cards" aria-label="平台账号">
      <li v-for="row in items" :key="row.id">
        <div class="account-card-heading"><strong>{{ row.real_name || row.username }}</strong><el-tag :type="row.status === 'active' ? 'success' : 'info'" effect="plain">{{ row.status === 'active' ? '正常' : '已停用' }}</el-tag></div>
        <p>{{ row.username }} · {{ roles[row.role] }}</p>
        <div class="account-actions">
          <el-button @click="edit(row)">编辑</el-button>
          <el-button :disabled="row.id === auth.user?.id" @click="toggle(row)">{{ row.status === 'active' ? '停用' : '启用' }}</el-button>
          <el-button @click="openReset(row)">{{ row.id === auth.user?.id ? '修改密码' : '重置密码' }}</el-button>
        </div>
      </li>
    </ul>
    <el-empty v-if="!loading && !items.length" class="account-empty" description="没有符合条件的账号" />

    <el-pagination
      v-model:current-page="page"
      :total="total"
      :page-size="20"
      layout="prev, pager, next, total"
      @current-change="load"
    />
    <el-dialog
      v-model="visible"
      :title="target ? '编辑账号' : '创建账号'"
      width="min(480px, 95vw)"
      @closed="form.password = ''"
    >
      <el-form label-width="90px">
        <el-form-item label="账号"
          ><el-input
            v-model="form.username"
            :disabled="!!target"
            maxlength="50"
        /></el-form-item>
        <el-form-item label="姓名"
          ><el-input v-model="form.real_name" maxlength="50"
        /></el-form-item>
        <el-form-item label="角色"
          ><el-select
            v-model="form.role"
            :disabled="target?.id === auth.user?.id"
          >
            <el-option
              v-for="(label, key) in roles"
              :key="key"
              :value="key"
              :label="label"
            /> </el-select
        ></el-form-item>
        <el-form-item v-if="!target" label="初始密码"
          ><el-input
            v-model="form.password"
            type="password"
            show-password
            placeholder="8–128 位"
        /></el-form-item>
      </el-form>
      <template #footer
        ><el-button @click="visible = false">取消</el-button
        ><el-button type="primary" :loading="saving" @click="save"
          >保存</el-button
        ></template
      >
    </el-dialog>
    <el-dialog
      v-model="resetVisible"
      :title="
        (resetTarget?.id === auth.user?.id ? '修改密码：' : '重置密码：') +
        resetTarget?.username
      "
      width="min(480px, 95vw)"
      @closed="clearPasswords"
    >
      <p v-if="resetTarget?.id !== auth.user?.id">
        旧登录凭证立即失效；请通过可信渠道将临时密码交给本人，下次登录须改密。
      </p>
      <label v-else class="field-label" for="current-password">原密码</label>
      <el-input
        v-if="resetTarget?.id === auth.user?.id"
        id="current-password"
        autocomplete="current-password"
        v-model="oldPassword"
        type="password"
        show-password
        placeholder="输入原密码"
        style="margin-bottom: 12px"
      />
      <label class="field-label" for="reset-password">{{
        resetTarget?.id === auth.user?.id ? "新密码" : "临时密码"
      }}</label>
      <el-input
        id="reset-password"
        autocomplete="new-password"
        v-model="password"
        type="password"
        show-password
        :placeholder="
          resetTarget?.id === auth.user?.id
            ? '输入8–128位新密码'
            : '输入8–128位临时密码'
        "
      />
      <template #footer
        ><el-button @click="resetVisible = false">取消</el-button
        ><el-button type="primary" :loading="saving" @click="reset">{{
          resetTarget?.id === auth.user?.id ? "确认修改" : "确认重置"
        }}</el-button></template
      >
    </el-dialog>
  </section>
</template>
<script setup>
import { ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { workflows } from "../api/workflows";
import { api, detail } from "../api";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore();
const roles = { student: "学生", ta: "助教", teacher: "教师", admin: "管理员" };
const q = ref(""),
  role = ref(""),
  page = ref(1),
  total = ref(0),
  items = ref([]);
const loading = ref(false),
  saving = ref(false),
  visible = ref(false),
  target = ref(null),
  form = ref({});
const resetVisible = ref(false),
  resetTarget = ref(null),
  password = ref(""),
  oldPassword = ref("");
function clearPasswords() {
  password.value = "";
  oldPassword.value = "";
}
function openReset(row) {
  resetTarget.value = row;
  clearPasswords();
  resetVisible.value = true;
}
async function load() {
  loading.value = true;
  try {
    const { data } = await workflows.users({
      q: q.value,
      role: role.value,
      page: page.value,
    });
    items.value = data.items;
    total.value = data.total;
  } catch (e) {
    ElMessage.error(detail(e, "加载失败"));
  } finally {
    loading.value = false;
  }
}
function search() {
  page.value = 1;
  load();
}
function edit(row) {
  target.value = row || null;
  form.value = row
    ? { username: row.username, real_name: row.real_name, role: row.role }
    : { username: "", real_name: "", role: "student", password: "" };
  visible.value = true;
}
async function save() {
  if (!form.value.username?.trim() || !form.value.real_name?.trim()) {
    ElMessage.warning("账号和姓名必填");
    return;
  }
  saving.value = true;
  try {
    if (target.value)
      await workflows.patchUser(target.value.id, {
        real_name: form.value.real_name,
        role: form.value.role,
      });
    else await workflows.createUser(form.value);
    visible.value = false;
    ElMessage.success("账号已保存");
    await load();
  } catch (e) {
    ElMessage.error(detail(e, "保存失败"));
  } finally {
    saving.value = false;
  }
}
async function toggle(row) {
  try {
    await ElMessageBox.confirm(
      "确认" +
        (row.status === "active" ? "停用" : "启用") +
        "账号 " +
        row.username +
        "？",
      "账号状态",
    );
    await workflows.patchUser(row.id, {
      status: row.status === "active" ? "disabled" : "active",
    });
    await load();
  } catch (e) {
    if (e !== "cancel" && e !== "close") ElMessage.error(detail(e, "更新失败"));
  }
}
async function reset() {
  saving.value = true;
  try {
    const own = resetTarget.value.id === auth.user?.id;
    if (own) await auth.changePassword(oldPassword.value, password.value);
    else await workflows.resetPassword(resetTarget.value.id, password.value);
    resetVisible.value = false;
    password.value = "";
    ElMessage.success(own ? "密码已修改" : "已重置，旧凭证已失效");
    await load();
  } catch (e) {
    ElMessage.error(detail(e, "修改密码失败"));
  } finally {
    saving.value = false;
  }
}
load();
</script>


<style scoped>
.account-cards, .account-empty { display: none; }
@media (max-width: 720px) {
  .account-table { display: none; }
  .account-cards { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  .account-cards li { background: white; border: 1px solid var(--ui-border); border-radius: 8px; padding: 12px; overflow-wrap: anywhere; }
  .account-card-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .account-cards p { margin: 5px 0 10px; color: var(--ui-secondary); font-size: 13px; }
  .account-actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .account-actions .el-button { margin: 0; }
  .account-empty { display: flex; }
}
</style>
