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
        <span class="login-eyebrow">{{ demoEnabled ? "隔离内测体验" : "欢迎使用智导" }}</span>
        <h2 class="title">{{ demoEnabled ? "选择一个角色进入" : "登录工作台" }}</h2>
        <p class="subtitle">
          {{
            demoEnabled
              ? "无需测试密码。此入口由后端确认当前是本机隔离副本，修改不会影响原演示库。"
              : "使用管理员开通的学号或工号登录，进入对应角色的工作区。"
          }}
        </p>

        <section v-if="demoEnabled" class="demo-entry" aria-labelledby="demo-entry-title">
          <div class="demo-entry-head">
            <div>
              <strong id="demo-entry-title">进入内测体验</strong>
              <p>五个角色使用互不暴露口令的一键登录。</p>
            </div>
            <span class="demo-badge">已校验隔离模式</span>
          </div>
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
              :aria-label="`以${role.label}身份进入内测`"
              :disabled="!!demoLoading"
              @click="onDemoLogin(role)"
            >
              <span class="demo-role-head">
                <strong>{{ role.label }}</strong>
                <code>{{ role.username }}</code>
              </span>
              <span>{{ role.write_scope }}</span>
              <small>{{ demoLoading === role.key ? "正在进入…" : role.recommendation }}</small>
            </button>
          </div>
          <p class="demo-note">
            内测账号可写，但全部操作只落在本机临时副本；正式环境不会显示或接受此入口。
          </p>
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
    <footer class="login-footer">智导 · 多智能体智能助教子系统</footer>

    <el-dialog
      v-model="showAccountHelp"
      title="如何获得智导账号？"
      width="min(520px, calc(100vw - 32px))"
    >
      <div class="account-help-dialog">
        <h3>{{ accountAccess.title }}</h3>
        <p>{{ accountAccess.summary }}</p>
        <ol>
          <li>通过课程群或课堂联系任课教师、课程管理员；内测用户也可直接使用本页的角色入口。</li>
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
    ElMessage.success(`已以${role.label}身份进入隔离内测`);
    router.push(homeFor(auth.user.role));
  } catch (e) {
    demoError.value = detail(e, "暂时无法进入隔离内测，请重新启动本地演示。");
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
  grid-template-columns: 1fr 420px;
  gap: 96px;
  align-items: center;
  padding: 56px 0;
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
.demo-entry {
  padding: 16px;
  margin-bottom: 18px;
  border: 1px solid color-mix(in srgb, var(--ui-primary) 28%, var(--ui-border));
  border-radius: 14px;
  background: color-mix(in srgb, var(--ui-primary) 5%, var(--ui-bg));
}
.demo-entry-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.demo-entry-head strong {
  font-size: 16px;
  color: var(--ui-text);
}
.demo-entry-head p {
  margin: 4px 0 0;
  color: var(--ui-secondary);
  font-size: 12px;
}
.demo-badge {
  flex: none;
  padding: 4px 8px;
  border-radius: 999px;
  color: var(--ui-primary);
  background: color-mix(in srgb, var(--ui-primary) 12%, transparent);
  font-size: 11px;
  font-weight: 600;
}
.demo-roles {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.demo-role {
  min-height: 96px;
  padding: 11px;
  border: 1px solid var(--ui-border);
  border-radius: 10px;
  background: var(--ui-bg);
  color: var(--ui-text);
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font: inherit;
  transition:
    border-color 0.18s ease,
    transform 0.18s ease;
}
.demo-role:last-child {
  grid-column: 1 / -1;
}
.demo-role:hover,
.demo-role:focus-visible {
  border-color: var(--ui-primary);
  transform: translateY(-1px);
  outline: none;
}
.demo-role:disabled {
  cursor: wait;
  opacity: 0.68;
  transform: none;
}
.demo-role-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
}
.demo-role-head strong {
  font-size: 13px;
}
.demo-role-head code {
  color: var(--ui-primary);
  font-size: 11px;
  background: transparent;
}
.demo-role > span:not(.demo-role-head),
.demo-role small {
  color: var(--ui-secondary);
  font-size: 11px;
  line-height: 1.5;
}
.demo-role small {
  margin-top: auto;
  color: var(--ui-muted);
}
.demo-note {
  margin: 10px 0 0;
  color: var(--ui-muted);
  font-size: 11px;
  line-height: 1.6;
}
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
    display: none;
  }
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
  .demo-roles {
    grid-template-columns: 1fr;
  }
  .demo-role,
  .demo-role:last-child {
    grid-column: auto;
    min-height: 86px;
  }
  .login-footer {
    font-size: 11px;
  }
}
</style>
