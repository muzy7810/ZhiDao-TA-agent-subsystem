<template>
  <div class="staff-shell">
    <aside class="sidebar">
      <router-link :to="homeFor(auth.user?.role)" class="brand">智导<span>ZHIDAO</span></router-link>
      <div class="workspace-name">{{ workspace.title }}</div>
      <nav aria-label="工作台导航">
        <router-link v-for="[path, label] in workspace.items" :key="path" :to="path" class="nav-item" :class="{ selected: route.path === path }" :aria-current="route.path === path ? 'page' : undefined">
          {{ label }}<el-tag v-if="path === '/admin/faq-admin' && faqPending" size="small" type="danger">{{ faqPending > 99 ? '99+' : faqPending }}</el-tag>
        </router-link>
      </nav>
      <p class="scope-note">{{ workspace.description }}</p>
    </aside>
    <div class="main-area">
      <header class="staff-header"><span>{{ workspace.title }}</span><div><span>{{ auth.user?.real_name }} · {{ auth.roleLabel }}</span><el-button link @click="onLogout">退出登录</el-button></div></header>
      <main class="content"><router-view :key="route.path" /></main>
    </div>
  </div>
</template>
<script setup>
import { computed, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { faqCandidates } from '../api/faq'
import { homeFor, workspaces } from '../roleAccess'
import { useAuthStore } from '../stores/auth'
const auth = useAuthStore(), route = useRoute(), router = useRouter(), faqPending = ref(null)
const workspace = computed(() => workspaces[auth.user?.role] || { title: '', items: [] })
provide('setFaqPendingCount', count => { faqPending.value = count })
watch([() => route.path, () => auth.user?.id], async ([path], previous, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  faqPending.value = null
  if (auth.user?.role !== 'ta' || path === '/admin/faq-admin') return
  try { const { data } = await faqCandidates(); if (active) faqPending.value = data.length } catch { /* 辅助徽标失败不阻断工作台。 */ }
}, { immediate: true })
function onLogout() { auth.logout(); router.push('/login') }
</script>
<style scoped>
.staff-shell{--staff-primary:#1677ff;--staff-text:#1f2937;--staff-border:#e5e9ef;display:flex;min-height:100vh;background:#f5f7fa;color:var(--staff-text)}
.sidebar{width:224px;flex-shrink:0;background:white;border-right:1px solid var(--staff-border);padding:32px 20px;box-sizing:border-box}.brand{font-size:25px;font-weight:750;color:#122844;text-decoration:none;display:flex;align-items:center;gap:12px}.brand span{font-size:10px;letter-spacing:2px;color:#60718a}.workspace-name{font-size:12px;color:#64748b;margin:40px 12px 12px}nav{display:grid;gap:8px}.nav-item{display:flex;align-items:center;justify-content:space-between;text-decoration:none;color:#475569;border-radius:8px;padding:12px;font-size:14px}.nav-item:hover{background:#f1f5f9}.nav-item.selected{color:#125cbd;background:#eaf2ff;font-weight:600}.nav-item:focus-visible,.brand:focus-visible{outline:3px solid #1677ff;outline-offset:3px}.scope-note{font-size:12px;line-height:1.9;color:#64748b;margin:32px 12px}.main-area{flex:1;min-width:0}.staff-header{height:72px;background:#fff;border-bottom:1px solid var(--staff-border);padding:0 32px;display:flex;justify-content:space-between;align-items:center;font-size:14px}.staff-header>div{display:flex;gap:20px;align-items:center}.content{padding:32px;max-width:1440px;margin:auto}@media(max-width:800px){.staff-shell{display:block}.sidebar{width:100%;padding:16px;border-right:0}.brand{font-size:20px}.workspace-name{margin:16px 8px 8px}nav{display:flex;flex-wrap:wrap;gap:4px}.nav-item{padding:10px}.scope-note{margin:12px 8px 0}.staff-header{padding:0 16px}.content{padding:20px 16px}.staff-header>span{display:none}}
</style>
