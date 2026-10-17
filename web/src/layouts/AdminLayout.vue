<template>
  <el-container class="admin-page">
    <el-header class="top-nav">
      <div class="left">
        <span class="brand">智导</span>
        <router-link to="/admin/dashboard" class="nav-item">全局看板</router-link>
        <router-link to="/admin/faq-admin" class="nav-item">FAQ 管理</router-link>
        <router-link v-if="auth.user?.role === 'ta'" to="/admin/personas" class="nav-item">人设卡</router-link>
        <router-link to="/admin/manage" class="nav-item">组管理</router-link>
        <router-link v-if="auth.user?.role === 'admin'" to="/admin/stats" class="nav-item">用量统计</router-link>
      </div>
      <div class="right">
        <span class="who">{{ auth.user?.real_name }}（{{ auth.roleLabel }}）</span>
        <el-button link type="danger" @click="onLogout">退出</el-button>
      </div>
    </el-header>
    <el-main class="content">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

function onLogout() {
  auth.logout()
  router.push('/login')
}
</script>

<style scoped>
.admin-page { min-height: 100vh; background: #f5f7fa; }
.top-nav {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.left { display: flex; align-items: center; gap: 18px; }
.brand { font-weight: 700; font-size: 17px; }
.nav-item {
  font-size: 14px;
  color: #606266;
  text-decoration: none;
  padding: 6px 4px;
}
.nav-item.router-link-active { color: #409eff; font-weight: 600; border-bottom: 2px solid #409eff; }
.right { display: flex; align-items: center; gap: 10px; }
.who { font-size: 13px; color: #606266; }
</style>
