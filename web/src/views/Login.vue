<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2 class="title">智导 · 多智能体智能助教</h2>
      <p class="subtitle">八种专业视角的虚拟研发团队，全天候在线</p>
      <el-form @submit.prevent="onLogin">
        <el-form-item>
          <el-input v-model="username" placeholder="用户名（学号 / 工号）" size="large" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="password" type="password" show-password placeholder="密码" size="large" />
        </el-form-item>
        <el-button type="primary" size="large" style="width: 100%" :loading="loading" native-type="submit">
          登 录
        </el-button>
      </el-form>
      <el-divider />
      <div class="demo-accounts">
        <div class="demo-title">演示账号（V0.1 种子数据）</div>
        <div>学生：stu101 / Stu@1234（第1组组长）</div>
        <div>学生：stu102 / Stu@1234（与 stu101 同组，可验证组内共享）</div>
        <div>管理员：admin / Admin@123456（首登强制改密）</div>
      </div>
    </el-card>

    <el-dialog
      v-model="auth.mustChangePassword"
      title="首次登录，请修改初始密码"
      width="420px"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
    >
      <el-form label-width="80px">
        <el-form-item label="原密码">
          <el-input v-model="oldPwd" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="newPwd" type="password" show-password placeholder="至少 6 位" />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input v-model="newPwd2" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button type="primary" :loading="changing" @click="onChangePassword">确认修改</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { ref } from 'vue'
import { detail } from '../api'
import { homeFor } from '../router'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const auth = useAuthStore()
const username = ref('')
const password = ref('')
const loading = ref(false)
const changing = ref(false)
const oldPwd = ref('')
const newPwd = ref('')
const newPwd2 = ref('')

async function onLogin() {
  if (!username.value || !password.value) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    ElMessage.success(`欢迎，${auth.user.real_name || auth.user.username}`)
    if (!auth.mustChangePassword) router.push(homeFor(auth.user.role))
  } catch (e) {
    ElMessage.error(detail(e, '登录失败，请检查用户名或密码'))
  } finally {
    loading.value = false
  }
}

async function onChangePassword() {
  if (newPwd.value.length < 6) {
    ElMessage.warning('新密码至少 6 位')
    return
  }
  if (newPwd.value !== newPwd2.value) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  changing.value = true
  try {
    await auth.changePassword(oldPwd.value, newPwd.value)
    ElMessage.success('密码修改成功')
    router.push(homeFor(auth.user.role))
  } catch (e) {
    ElMessage.error(detail(e, '修改失败'))
  } finally {
    changing.value = false
  }
}
</script>

<style scoped>
.login-wrap {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
}
.login-card {
  width: 400px;
  padding: 8px 12px;
}
.title {
  text-align: center;
  margin: 4px 0 4px;
}
.subtitle {
  text-align: center;
  color: #909399;
  font-size: 13px;
  margin: 0 0 20px;
}
.demo-accounts {
  font-size: 12px;
  color: #909399;
  line-height: 1.8;
}
.demo-title {
  font-weight: 600;
  color: #606266;
}
</style>
