<template>
  <el-container class="admin-page">
    <el-header class="top-nav">
      <div class="left">
        <span class="brand">智导</span>
        <router-link to="/admin/dashboard" class="nav-item">全局看板</router-link>
        <router-link to="/admin/faq-admin" class="nav-item" :aria-label="faqNavLabel">
          <el-badge v-if="canReviewFaq" :value="faqPending ?? 0" :max="99" :hidden="!faqPending" class="faq-badge">
            <span>FAQ 管理</span>
          </el-badge>
          <span v-else>FAQ 管理</span>
        </router-link>
        <router-link v-if="auth.user?.role === 'ta'" to="/admin/personas" class="nav-item">人设卡</router-link>
        <router-link to="/admin/manage" class="nav-item">组管理</router-link>
        <router-link v-if="auth.user?.role === 'admin'" to="/admin/stats" class="nav-item">用量统计</router-link>
        <router-link v-if="auth.user?.role === 'admin'" to="/admin/users" class="nav-item">账号管理</router-link>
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
import { computed, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { faqCandidates } from '../api/faq'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const faqPending = ref(null)
const canReviewFaq = computed(() => ['ta', 'teacher'].includes(auth.user?.role))
const faqNavLabel = computed(() => faqPending.value > 0
  ? `FAQ 管理，${faqPending.value} 条候选待审`
  : 'FAQ 管理')

// 审核页复用已加载的队列更新徽标，入库后立即同步，无需轮询。
provide('setFaqPendingCount', (count) => { faqPending.value = count })

watch([() => route.path, () => auth.user?.id], async ([path], _previous, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  faqPending.value = null
  // 管理员无审核权限；审核页自行上报队列长度，避免重复请求。
  if (!canReviewFaq.value || path === '/admin/faq-admin') return
  try {
    const { data } = await faqCandidates()
    if (active) faqPending.value = data.length
  } catch {
    // 辅助徽标失败时隐藏；不影响页面原有加载与错误提示。
  }
}, { immediate: true })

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
.faq-badge { margin-right: 10px; }
.right { display: flex; align-items: center; gap: 10px; }
.who { font-size: 13px; color: #606266; }
</style>
