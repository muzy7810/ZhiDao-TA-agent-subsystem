<template>
  <div class="login-wrap">
    <div class="login-brand">
      <span class="brand-symbol">Z</span
      ><span>智导 <small>教学项目工作台</small></span>
    </div>
    <main class="login-main">
      <section class="login-intro">
        <span class="login-eyebrow">连接问题、计划与成果</span>
        <h1>让每一步学习<br />都有方向。</h1>
        <p>
          与虚拟研发团队讨论问题，用研究规划推进任务，以源码与快照核对进展。
        </p>
        <div class="login-features">
          <div>
            <span>01</span>
            <div>
              <strong>多角色协同指导</strong>
              <p>按问题自动分配，或选择角色共同讨论。</p>
            </div>
          </div>
          <div>
            <span>02</span>
            <div>
              <strong>项目过程有据可查</strong>
              <p>任务书、规划和代码证据在同一处衔接。</p>
            </div>
          </div>
          <div>
            <span>03</span>
            <div>
              <strong>各端分工清晰</strong>
              <p>学生推进项目，教师与助教跟进指导。</p>
            </div>
          </div>
        </div>
      </section>
      <el-card class="login-card">
        <span class="login-eyebrow">欢迎使用智导</span>
        <h2 class="title">{{ demoEnabled ? "选择身份，进入工作台" : "登录工作台" }}</h2>
        <p class="subtitle">{{ demoEnabled ? "使用下方的演示账号体验对应工作台。" : "使用课程管理员开通的账号登录。" }}</p>
        <section v-if="demoEnabled" class="demo-entry" aria-label="演示账号" :aria-busy="!!demoLoading">
          <el-alert
            v-if="demoError"
            class="login-error"
            :title="demoError"
            type="error"
            show-icon
            :closable="false"
          />
          <div class="demo-roles">
            <button
              v-for="role in demoRoles"
              :key="role.key"
              type="button"
              class="demo-role"
              :data-demo-role="role.key"
              :aria-label="`以${role.label}身份进入工作台`"
              :disabled="!!demoLoading || loading"
              @click="onDemoLogin(role)"
            >
              <span class="demo-role-head"><strong>{{ role.label }}</strong><span aria-hidden="true">↗</span></span>
              <span>{{ demoLoading === role.key ? "正在进入工作台…" : roleSummary[role.key] }}</span>
            </button>
          </div>
        </section>

        <el-divider v-if="demoEnabled">或使用已开通的账号</el-divider>
        <el-form label-position="top" @submit.prevent="onLogin">
          <el-form-item label="账号">
            <el-input
              v-model="username"
              autocomplete="username"
              placeholder="用户名（学号 / 工号）"
              size="large"
            />
          </el-form-item>
          <el-form-item label="密码">
            <el-input
              v-model="password"
              autocomplete="current-password"
              type="password"
              show-password
              placeholder="密码"
              size="large"
            />
          </el-form-item>
          <el-alert
            v-if="loginError"
            class="login-error"
            :title="loginError"
            type="error"
            show-icon
            :closable="false"
          />
          <el-button
            type="primary"
            size="large"
            style="width: 100%"
            :loading="loading"
            :disabled="!!demoLoading"
            native-type="submit"
          >
            登 录
          </el-button>
        </el-form>
        <div class="account-help">
          <span>还没有账号？</span>
          <button type="button" class="help-link" @click="showAccountHelp = true">
            如何获得账号？
          </button>
        </div>
      </el-card>
    </main>
    <footer class="login-footer">智导 · 高校 AI 项目教学工作台</footer>

    <el-dialog
      v-model="showAccountHelp"
      title="如何获得智导账号？"
      width="min(520px, calc(100vw - 32px))"
    >
      <div class="account-help-dialog">
        <h3>{{ accountAccess.title }}</h3>
        <p>{{ accountAccess.summary }}</p>
        <ol>
          <li>通过课程群或课堂联系任课教师或课程管理员。</li>
          <li>提供学号或工号、姓名、班级和课程信息，说明需要学生、助教或教师身份。</li>
          <li>管理员确认后创建账号。初始密码应通过单独、可信的渠道交给本人。</li>
          <li>首次登录必须设置自己的新密码；忘记密码时联系管理员重置，不要共用账号。</li>
        </ol>
        <el-alert
          title="智导不开放公开注册，也不能自行选择教师或管理员身份。"
          type="info"
          :closable="false"
          show-icon
        />
      </div>
      <template #footer>
        <el-button
          v-if="accountAccess.request_url"
          type="primary"
          tag="a"
          :href="accountAccess.request_url"
          target="_blank"
          rel="noopener noreferrer"
        >
          打开课程申请入口
        </el-button>
        <el-button @click="showAccountHelp = false">我知道了</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="auth.mustChangePassword"
      title="首次登录：设置你自己的密码"
      width="min(420px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
    >
      <p class="password-intro">
        当前账号是 <strong>{{ auth.user?.username }}</strong>。管理员提供的密码只用于首次登录。
        设置新密码后，旧密码和旧登录凭证会立即失效。
      </p>
      <ul class="password-help">
        <li>至少 12 位，最多 128 位。</li>
        <li>至少包含 8 种不同字符，不要使用姓名、学号或公开示例密码。</li>
        <li>完成后会自动进入与你的角色对应的工作区。</li>
      </ul>
      <el-form label-width="96px">
        <el-form-item label="原密码">
          <el-input
            v-model="oldPwd"
            autocomplete="current-password"
            type="password"
            show-password
          />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input
            v-model="newPwd"
            autocomplete="new-password"
            type="password"
            show-password
            placeholder="至少 12 位，至少 8 种不同字符"
          />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input
            v-model="newPwd2"
            autocomplete="new-password"
            type="password"
            show-password
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="changing" @click="cancelForcedLogin"
          >退出并切换账号</el-button
        >
        <el-button type="primary" :loading="changing" @click="onChangePassword"
          >确认修改</el-button
        >
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus";
import { useRouter } from "vue-router";
import { computed, onMounted, ref } from "vue";
import { api, detail } from "../api";
import { homeFor } from "../router";
import { useAuthStore } from "../stores/auth";

const router = useRouter();
const auth = useAuthStore();
const username = ref("");
const password = ref("");
const loading = ref(false);
const changing = ref(false);
const oldPwd = ref("");
const newPwd = ref("");
const newPwd2 = ref("");
const showAccountHelp = ref(false);
const demoLoading = ref("");
const loginError = ref("");
const demoError = ref("");
const entryOptions = ref({
  demo_login_enabled: false,
  demo_roles: [],
  account_access: {
    title: "账号由课程管理员统一开通",
    summary:
      "智导不开放匿名注册。请通过课程群联系任课教师或课程管理员，提供身份信息并领取初始密码。",
    request_url: "",
  },
});

const demoEnabled = computed(() => entryOptions.value.demo_login_enabled);
const roleSummary = {
  admin: "管理账号和平台服务",
  teacher: "查看全班项目与风险",
  ta: "跟进课题组和答疑",
  student_leader: "维护任务书与规划",
  student_member: "查看任务与项目进展",
};
const demoRoles = computed(() => entryOptions.value.demo_roles || []);
const accountAccess = computed(() => entryOptions.value.account_access);

onMounted(async () => {
  try {
    const { data } = await api.getEntryOptions();
    entryOptions.value = data;
  } catch {
    // The regular password form remains usable if capability discovery is unavailable.
  }
});

async function onLogin() {
  loginError.value = "";
  if (!username.value || !password.value) {
    loginError.value = "请输入账号和密码。";
    return;
  }
  loading.value = true;
  try {
    await auth.login(username.value.trim(), password.value);
    ElMessage.success(`欢迎，${auth.user.real_name || auth.user.username}`);
    if (auth.mustChangePassword) {
      oldPwd.value = password.value;
    } else {
      router.push(homeFor(auth.user.role));
    }
  } catch (e) {
    const message = detail(e, "登录失败，请检查账号和密码。");
    if (e?.response?.status === 401) {
      loginError.value =
        message +
        " 请核对学号/工号与管理员提供的初始密码；仍无法登录时，请联系课程管理员确认账号状态或重置密码。";
    } else if (e?.response?.status === 429) {
      loginError.value = message + " 请稍等一分钟后再试，或联系管理员排查账号。";
    } else {
      loginError.value = message;
    }
  } finally {
    loading.value = false;
  }
}

async function onDemoLogin(role) {
  if (demoLoading.value) return;
  demoError.value = "";
  demoLoading.value = role.key;
  try {
    await auth.demoLogin(role.key);
    ElMessage.success(`已以${role.label}身份进入工作台`);
    router.push(homeFor(auth.user.role));
  } catch (e) {
    demoError.value = e?.response?.status === 429 ? "操作太频繁，请稍后再试。" : "暂时无法进入工作台。请重试，或使用课程账号登录。";
  } finally {
    demoLoading.value = "";
  }
}

function cancelForcedLogin() {
  auth.logout();
  oldPwd.value = "";
  newPwd.value = "";
  newPwd2.value = "";
  password.value = "";
  loginError.value = "";
}

async function onChangePassword() {
  if (newPwd.value.length < 12) {
    ElMessage.warning("新密码至少 12 位");
    return;
  }
  if (new Set(newPwd.value).size < 8) {
    ElMessage.warning("请增加不同字符，避免重复或过于简单的密码");
    return;
  }
  if (newPwd.value !== newPwd2.value) {
    ElMessage.warning("两次输入的新密码不一致");
    return;
  }
  changing.value = true;
  try {
    await auth.changePassword(oldPwd.value, newPwd.value);
    ElMessage.success("密码修改成功");
    router.push(homeFor(auth.user.role));
  } catch (e) {
    ElMessage.error(detail(e, "修改失败"));
  } finally {
    changing.value = false;
  }
}
</script>

<style scoped>
.login-wrap {
  min-height: 100dvh;
  padding: 36px 5vw 20px;
  background: var(--ui-bg);
  display: flex;
  flex-direction: column;
}
.login-brand {
  display: flex;
  gap: 12px;
  align-items: center;
  font-size: 23px;
  font-weight: 650;
  color: var(--ui-text);
}
.login-brand small {
  font-size: 12px;
  color: var(--ui-muted);
  font-weight: 400;
  margin-left: 12px;
}
.login-main {
  width: 100%;
  max-width: 1120px;
  flex: 1;
  align-self: center;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 450px);
  gap: clamp(32px, 7vw, 100px);
  align-items: center;
  padding: 32px 0;
}
.login-intro h1 {
  font-size: 42px;
  letter-spacing: -1px;
  line-height: 1.45;
  margin: 16px 0 20px;
  font-weight: 650;
}
.login-intro > p {
  max-width: 440px;
  line-height: 1.9;
  color: var(--ui-secondary);
  font-size: 15px;
}
.login-eyebrow {
  font-size: 12px;
  color: var(--ui-primary);
  font-weight: 600;
  letter-spacing: 1px;
}
.login-features {
  margin-top: 36px;
  display: grid;
  gap: 24px;
}
.login-features > div {
  display: flex;
  gap: 16px;
}
.login-features > div > span {
  font:
    12px/24px ui-monospace,
    Consolas,
    monospace;
  color: var(--ui-primary);
}
.login-features strong {
  font-size: 14px;
  font-weight: 600;
}
.login-features p {
  font-size: 13px;
  color: var(--ui-muted);
  margin: 4px 0 0;
}
.login-card {
  width: 100%;
  padding: 12px;
  border: 1px solid var(--ui-border);
}
.title {
  text-align: left;
  margin: 12px 0 8px;
  font-size: 24px;
}
.subtitle {
  font-size: 13px;
  line-height: 1.8;
  color: var(--ui-secondary);
  margin: 0 0 20px;
}
.demo-entry { margin-bottom: 20px; }
.demo-roles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.demo-role {
  min-width: 0; min-height: 66px; padding: 9px 11px; border: 1px solid var(--ui-border);
  border-radius: 10px; background: var(--ui-primary-soft); color: var(--ui-secondary);
  text-align: left; display: grid; align-content: center; gap: 3px; font-size: 12px;
}
.demo-role:last-child { grid-column: 1 / -1; }
.demo-role:hover, .demo-role:focus-visible { border-color: var(--ui-primary); }
.demo-role:disabled { cursor: wait; opacity: .75; }
.demo-role-head { display: flex; align-items: center; justify-content: space-between; gap: 5px; color: var(--ui-primary); font-size: 14px; }
.login-error {
  margin-bottom: 14px;
  text-align: left;
}
.account-help {
  display: flex;
  justify-content: center;
  gap: 4px;
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--ui-border);
  color: var(--ui-muted);
  font-size: 12px;
}
.help-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--ui-primary);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.help-link:hover,
.help-link:focus-visible {
  text-decoration: underline;
  outline: none;
}
.account-help-dialog h3 {
  margin: 0 0 8px;
  font-size: 17px;
}
.account-help-dialog p {
  margin: 0 0 14px;
  color: var(--ui-secondary);
  line-height: 1.8;
}
.account-help-dialog ol {
  margin: 0 0 18px;
  padding-left: 22px;
  color: var(--ui-secondary);
  line-height: 1.9;
}
.password-intro {
  margin: 0 0 12px;
  color: var(--ui-secondary);
  line-height: 1.8;
}
.password-help {
  margin: 0 0 18px;
  padding: 12px 12px 12px 30px;
  border-radius: 10px;
  background: var(--ui-bg);
  color: var(--ui-secondary);
  font-size: 12px;
  line-height: 1.8;
}
.login-footer {
  text-align: center;
  font-size: 12px;
  color: var(--ui-muted);
  margin-top: auto;
}
.login-card :deep(.el-divider) {
  margin: 20px 0 14px;
}
.login-card :deep(.el-divider__text) {
  padding: 0 10px;
  font-size: 12px;
  white-space: nowrap;
}
.login-card :deep(.el-card__body) {
  padding: 24px;
}
.login-card :deep(.el-form-item) {
  margin-bottom: 20px;
}
@media (max-width: 1000px) {
  .login-main {
    gap: 40px;
    grid-template-columns: 1fr 400px;
  }
  .login-intro h1 {
    font-size: 34px;
  }
}
@media (max-width: 767px) {
  .login-wrap {
    padding: 24px 16px 16px;
  }
  .login-main {
    display: block;
    padding: 32px 0;
    max-width: 440px;
  }
  .login-intro {
    display: block;
    margin-bottom: 22px;
  }
  .login-intro h1 { margin: 8px 0; font-size: 26px; }
  .login-intro h1 br, .login-features { display: none; }
  .login-intro > p { margin: 0; font-size: 13px; }
  .login-card {
    padding: 4px;
  }
  .login-brand {
    font-size: 20px;
  }
  .login-brand small {
    display: none;
  }
  .login-card :deep(.el-card__body) {
    padding: 20px;
  }
  .login-footer {
    font-size: 11px;
  }
}
</style>
