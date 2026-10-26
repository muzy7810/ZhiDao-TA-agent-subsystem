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
        <h2 class="title">登录工作台</h2>
        <p class="subtitle">使用学号或工号登录，进入对应角色的工作区。</p>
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
        <el-divider />
        <el-collapse v-if="isDevelopment" class="demo-collapse">
          <el-collapse-item name="demo">
            <template #title>
              <span class="demo-title">演示账号（种子数据，点击展开）</span>
            </template>
            <div class="demo-accounts">
              <div>学生（第1组组长）：stu101 / Stu@1234</div>
              <div>学生（同组，验证组内共享）：stu102 / Stu@1234</div>
              <div>助教：ta001 / Ta@123456</div>
              <div>教师：teacher001 / Teacher@123</div>
              <div>管理员（首登强制改密）：admin / Admin@123456</div>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-card>
    </main>
    <footer class="login-footer">智导 · 多智能体智能助教子系统</footer>

    <el-dialog
      v-model="auth.mustChangePassword"
      title="首次登录，请修改初始密码"
      width="min(420px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
    >
      <el-form label-width="80px">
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
            placeholder="建议至少 12 位，避免重复字符和示例密码"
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
import { ref } from "vue";
import { detail } from "../api";
import { homeFor } from "../router";
import { useAuthStore } from "../stores/auth";

const isDevelopment = import.meta.env.DEV;
const router = useRouter();
const auth = useAuthStore();
const username = ref("");
const password = ref("");
const loading = ref(false);
const changing = ref(false);
const oldPwd = ref("");
const newPwd = ref("");
const newPwd2 = ref("");

async function onLogin() {
  if (!username.value || !password.value) {
    ElMessage.warning("请输入用户名和密码");
    return;
  }
  loading.value = true;
  try {
    await auth.login(username.value.trim(), password.value);
    ElMessage.success(`欢迎，${auth.user.real_name || auth.user.username}`);
    if (!auth.mustChangePassword) router.push(homeFor(auth.user.role));
  } catch (e) {
    ElMessage.error(detail(e, "登录失败，请检查用户名或密码"));
  } finally {
    loading.value = false;
  }
}

function cancelForcedLogin() {
  auth.logout();
  oldPwd.value = "";
  newPwd.value = "";
  newPwd2.value = "";
  password.value = "";
}

async function onChangePassword() {
  if (newPwd.value.length < 6) {
    ElMessage.warning("新密码至少 6 位");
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
  margin: 0 0 28px;
}
.demo-accounts {
  font-size: 12px;
  line-height: 2;
  color: var(--ui-secondary);
}
.demo-title {
  font-size: 12px;
  color: var(--ui-muted);
}
.login-footer {
  text-align: center;
  font-size: 12px;
  color: var(--ui-muted);
  margin-top: auto;
}
.demo-collapse {
  border: 0;
}
.login-card :deep(.el-collapse-item__header) {
  font-size: 12px;
}
.login-card :deep(.el-divider) {
  margin: 24px 0 12px;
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
  .login-footer {
    font-size: 11px;
  }
}
</style>
